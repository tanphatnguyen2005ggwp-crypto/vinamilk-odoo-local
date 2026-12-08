<?php
/**
 * Real End-to-End verification inside WordPress:
 * 1) Submits real Contact Form 7 form -> triggers wpcf7_mail_sent -> wp_odoo_bridge -> Odoo crm.lead
 * 2) Creates real WooCommerce COD order -> triggers WC Webhook order.created -> wp_odoo_bridge -> Odoo sale.order
 * 3) Deletes the temporary WC order in WordPress so WP Admin Orders list stays clean for manual demo.
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit( 1 );
}

// 1. Trigger Contact Form 7 submission
$forms = get_posts(
    array(
        'post_type'   => 'wpcf7_contact_form',
        'title'       => 'Form đăng ký tư vấn Vinamilk',
        'post_status' => 'any',
        'numberposts' => 1,
    )
);
if ( empty( $forms ) ) {
    fwrite( STDERR, "Missing CF7 form\n" );
    exit( 1 );
}
$cf7_id = $forms[0]->ID;
$cf7_form = wpcf7_contact_form( $cf7_id );

$_POST = array(
    '_wpcf7'          => (string) $cf7_id,
    '_wpcf7_version'  => defined( 'WPCF7_VERSION' ) ? WPCF7_VERSION : '6.0',
    '_wpcf7_locale'   => 'vi',
    '_wpcf7_unit_tag' => 'wpcf7-f' . $cf7_id . '-p1-o1',
    'ho_ten'          => 'Trần Quốc Tuấn (E2E CF7 WordPress)',
    'sdt'             => '0918777666',
    'email'           => 'cf7.e2e.a48@example.invalid',
    'nhu_cau'         => 'Tư vấn gói sữa tươi Vinamilk 100% giao tận nhà hàng tuần',
);
$_SERVER['REQUEST_METHOD'] = 'POST';

$cf7_result = $cf7_form->submit();

// 2. Create real WooCommerce COD Order (triggers active WC Webhook order.created synchronously)
$p1_id = wc_get_product_id_by_sku( 'SP001' );
$p3_id = wc_get_product_id_by_sku( 'SP003' );
if ( ! $p1_id || ! $p3_id ) {
    fwrite( STDERR, "Missing WC products SP001/SP003\n" );
    exit( 1 );
}

$order = new WC_Order();
$order->add_product( wc_get_product( $p1_id ), 1 );
$order->add_product( wc_get_product( $p3_id ), 2 );
$address = array(
    'first_name' => 'Hoàng Lan',
    'last_name'  => 'Phương (E2E Woo COD)',
    'email'      => 'woo.e2e.a48@example.invalid',
    'phone'      => '0918555444',
    'address_1'  => '10 Tân Trào, Phường Tân Phú, Quận 7',
    'city'       => 'TP. Hồ Chí Minh',
    'country'    => 'VN',
);
$order->set_address( $address, 'billing' );
$order->set_address( $address, 'shipping' );
$order->set_payment_method( 'cod' );
$order->set_payment_method_title( 'Trả tiền mặt khi nhận hàng (COD)' );
$order->set_customer_note( 'Đơn COD kiểm thử End-to-End từ WooCommerce sang Odoo 18' );
$order->calculate_totals();
$order->set_status( 'processing', 'Khách đặt đơn COD trên Vinamilk Shop Demo' );
$wc_order_id = $order->save();

// Clean temporary WC order from WordPress DB at shutdown priority 99 (after webhook delivery at priority 10)
add_action( 'shutdown', function () use ( $wc_order_id ) {
    $o = wc_get_order( $wc_order_id );
    if ( $o ) {
        $o->delete( true );
    }
}, 99 );

echo 'VINAMILK_WP_E2E=' . wp_json_encode(
    array(
        'cf7_id'       => $cf7_id,
        'cf7_status'   => isset( $cf7_result['status'] ) ? $cf7_result['status'] : 'unknown',
        'cf7_message'  => isset( $cf7_result['message'] ) ? $cf7_result['message'] : '',
        'wc_order_id'  => $wc_order_id,
    ),
    JSON_UNESCAPED_UNICODE
) . PHP_EOL;
