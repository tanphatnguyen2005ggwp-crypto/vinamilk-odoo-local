<?php
/**
 * Plugin Name: Vinamilk A4.8 - WordPress & WooCommerce -> Odoo 18 Bridge Hook
 * Description: Mở khóa webhook nội bộ sang wp_odoo_bridge:18081 và tự động đẩy Contact Form 7 / WooCommerce sang Odoo 18.
 * Version: 1.0.0
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit;
}

@ini_set( 'memory_limit', '512M' );

define( 'VINAMILK_A48_BRIDGE_BASE', 'http://wp_odoo_bridge:18081' );

/**
 * 1. Cho phép WordPress & WooCommerce gọi HTTP nội bộ tới container wp_odoo_bridge cổng 18081.
 */
add_filter( 'http_request_host_is_external', function ( $external, $host, $url ) {
    $allowed_hosts = array( 'wp_odoo_bridge', 'host.docker.internal', '127.0.0.1', 'localhost' );
    if ( in_array( strtolower( (string) $host ), $allowed_hosts, true ) ) {
        return true;
    }
    return $external;
}, 10, 3 );

add_filter( 'http_allowed_safe_ports', function ( $ports ) {
    foreach ( array( 18080, 18081, 18070 ) as $custom_port ) {
        if ( ! in_array( $custom_port, $ports, true ) ) {
            $ports[] = $custom_port;
        }
    }
    return $ports;
} );

add_filter( 'http_request_reject_unsafe_urls', '__return_false' );

add_filter( 'http_request_args', function ( $args, $url ) {
    if ( is_string( $url ) && ( strpos( $url, 'wp_odoo_bridge' ) !== false || strpos( $url, ':18081' ) !== false ) ) {
        $args['reject_unsafe_urls'] = false;
    }
    return $args;
}, 10, 2 );

/**
 * 2. Môi trường Docker demo cục bộ không cài SMTP/sendmail:
 *    Giả lập gửi mail cục bộ thành công để Contact Form 7 kích hoạt wpcf7_mail_sent
 *    và WooCommerce COD Checkout phản hồi tức thì.
 */
add_filter( 'pre_wp_mail', function ( $null, $atts ) {
    return true;
}, 10, 2 );

/**
 * 3. Đồng bộ đơn hàng WooCommerce sang Odoo 18 cho cả Block Checkout & Classic Checkout
 *    ngay khi đơn hoàn tất (đã có đầy đủ line_items, SKU, billing) và chống gửi trùng bằng _vinamilk_odoo_synced.
 */
function vinamilk_a48_sync_woo_order_to_odoo( $order_or_id ) {
    if ( ! function_exists( 'wc_get_order' ) ) {
        return array( 'status' => 'skipped', 'reason' => 'woocommerce_not_loaded' );
    }
    $order = ( is_object( $order_or_id ) && is_a( $order_or_id, 'WC_Order' ) )
        ? $order_or_id
        : wc_get_order( (int) $order_or_id );

    if ( ! $order ) {
        return array( 'status' => 'skipped', 'reason' => 'order_not_found' );
    }

    $status = strtolower( (string) $order->get_status() );
    if ( in_array( $status, array( 'checkout-draft', 'wc-checkout-draft', 'auto-draft', 'trash' ), true ) ) {
        return array( 'status' => 'ignored', 'reason' => 'draft_or_empty' );
    }

    $already_synced = $order->get_meta( '_vinamilk_odoo_synced', true );
    if ( ! empty( $already_synced ) ) {
        return array( 'status' => 'already_synced', 'odoo_ref' => $already_synced );
    }

    $items = $order->get_items();
    if ( empty( $items ) ) {
        return array( 'status' => 'ignored', 'reason' => 'draft_or_empty' );
    }

    $line_items = array();
    foreach ( $items as $item ) {
        if ( ! is_object( $item ) || ! method_exists( $item, 'get_product' ) ) {
            continue;
        }
        $product = $item->get_product();
        $sku     = $product ? trim( (string) $product->get_sku() ) : '';
        $qty     = (float) $item->get_quantity();
        if ( $qty <= 0 ) {
            $qty = 1.0;
        }
        $subtotal   = method_exists( $item, 'get_subtotal' ) ? (float) $item->get_subtotal() : 0.0;
        $unit_price = ( $subtotal > 0 ) ? ( $subtotal / $qty ) : ( $product ? (float) $product->get_price() : 0.0 );

        $line_items[] = array(
            'name'       => (string) $item->get_name(),
            'product_id' => (int) $item->get_product_id(),
            'sku'        => $sku,
            'quantity'   => $qty,
            'price'      => $unit_price,
        );
    }

    if ( empty( $line_items ) ) {
        return array( 'status' => 'ignored', 'reason' => 'draft_or_empty' );
    }

    $phone = trim( (string) $order->get_billing_phone() );
    if ( $phone === '' && method_exists( $order, 'get_shipping_phone' ) ) {
        $phone = trim( (string) $order->get_shipping_phone() );
    }

    $payload = array(
        'id'            => (int) $order->get_id(),
        'number'        => (string) $order->get_order_number(),
        'status'        => $status,
        'currency'      => (string) $order->get_currency(),
        'total'         => (string) $order->get_total(),
        'customer_note' => (string) $order->get_customer_note(),
        'billing'       => array(
            'first_name' => (string) ( $order->get_billing_first_name() ?: $order->get_shipping_first_name() ),
            'last_name'  => (string) ( $order->get_billing_last_name() ?: $order->get_shipping_last_name() ),
            'email'      => (string) $order->get_billing_email(),
            'phone'      => $phone,
            'address_1'  => (string) ( $order->get_billing_address_1() ?: $order->get_shipping_address_1() ),
            'city'       => (string) ( $order->get_billing_city() ?: $order->get_shipping_city() ),
        ),
        'line_items'    => $line_items,
    );

    $response = wp_remote_post(
        VINAMILK_A48_BRIDGE_BASE . '/webhook/woo-order',
        array(
            'method'      => 'POST',
            'timeout'     => 20,
            'redirection' => 0,
            'blocking'    => true,
            'headers'     => array(
                'Content-Type'       => 'application/json; charset=utf-8',
                'X-WC-Webhook-Topic' => 'order.created',
            ),
            'body'        => wp_json_encode( $payload, JSON_UNESCAPED_UNICODE ),
        )
    );

    if ( is_wp_error( $response ) ) {
        return array( 'status' => 'error', 'message' => $response->get_error_message() );
    }

    $http_code = (int) wp_remote_retrieve_response_code( $response );
    $decoded   = json_decode( (string) wp_remote_retrieve_body( $response ), true );

    if ( $http_code === 200 && is_array( $decoded ) && isset( $decoded['status'] ) && $decoded['status'] === 'ok' && empty( $decoded['ping'] ) ) {
        $sync_marker = ! empty( $decoded['order_name'] ) ? (string) $decoded['order_name'] : 'synced';
        $order->update_meta_data( '_vinamilk_odoo_synced', $sync_marker );
        $order->save_meta_data();
    }

    return is_array( $decoded ) ? $decoded : array( 'status' => 'http_' . $http_code );
}

// Block Checkout (WooCommerce Store API)
add_action( 'woocommerce_store_api_checkout_order_processed', function ( $order ) {
    vinamilk_a48_sync_woo_order_to_odoo( $order );
}, 20, 1 );

// Classic Checkout (Shortcode [woocommerce_checkout])
add_action( 'woocommerce_checkout_order_processed', function ( $order_id ) {
    vinamilk_a48_sync_woo_order_to_odoo( $order_id );
}, 20, 1 );

// Chặn WC Webhook gửi trùng nếu đơn đang ở checkout-draft hoặc đã có cờ _vinamilk_odoo_synced
add_filter( 'woocommerce_webhook_should_deliver', function ( $should_deliver, $webhook, $arg ) {
    if ( ! $should_deliver || ! is_object( $webhook ) || ! method_exists( $webhook, 'get_topic' ) ) {
        return $should_deliver;
    }
    if ( strpos( (string) $webhook->get_topic(), 'order.' ) === 0 && function_exists( 'wc_get_order' ) ) {
        $order = wc_get_order( (int) $arg );
        if ( ! $order ) {
            return false;
        }
        $st = strtolower( (string) $order->get_status() );
        if ( in_array( $st, array( 'checkout-draft', 'wc-checkout-draft', 'auto-draft' ), true ) ) {
            return false;
        }
        if ( ! empty( $order->get_meta( '_vinamilk_odoo_synced', true ) ) ) {
            return false;
        }
    }
    return $should_deliver;
}, 10, 3 );

/**
 * 4. Bắt sự kiện wpcf7_mail_sent của Contact Form 7 -> POST JSON sang wp_odoo_bridge.
 */
add_action( 'wpcf7_mail_sent', function ( $contact_form ) {
    if ( ! class_exists( 'WPCF7_Submission' ) ) {
        return;
    }
    $submission = WPCF7_Submission::get_instance();
    if ( ! $submission ) {
        return;
    }
    $posted = $submission->get_posted_data();
    if ( ! is_array( $posted ) ) {
        return;
    }

    $pick = function ( array $keys ) use ( $posted ) {
        foreach ( $keys as $k ) {
            if ( isset( $posted[ $k ] ) ) {
                $val = $posted[ $k ];
                if ( is_array( $val ) ) {
                    $val = implode( ', ', $val );
                }
                $val = trim( (string) $val );
                if ( $val !== '' ) {
                    return $val;
                }
            }
        }
        return '';
    };

    $payload = array(
        'ho_ten'  => $pick( array( 'ho_ten', 'your-name', 'full_name', 'name' ) ),
        'sdt'     => $pick( array( 'sdt', 'your-phone', 'so_dien_thoai', 'phone', 'tel' ) ),
        'email'   => $pick( array( 'email', 'your-email', 'email_from' ) ),
        'nhu_cau' => $pick( array( 'nhu_cau', 'your-message', 'message', 'need' ) ),
        'form_id' => method_exists( $contact_form, 'id' ) ? $contact_form->id() : 0,
    );

    wp_remote_post(
        VINAMILK_A48_BRIDGE_BASE . '/webhook/wp-lead',
        array(
            'method'      => 'POST',
            'timeout'     => 15,
            'redirection' => 0,
            'blocking'    => true,
            'headers'     => array( 'Content-Type' => 'application/json; charset=utf-8' ),
            'body'        => wp_json_encode( $payload, JSON_UNESCAPED_UNICODE ),
        )
    );
}, 10, 1 );
