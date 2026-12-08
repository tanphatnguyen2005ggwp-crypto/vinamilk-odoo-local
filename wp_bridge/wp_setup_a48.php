<?php
/**
 * Idempotent WP-CLI setup script for Vinamilk Shop Demo (A4.8 Step 2).
 * Run via: wp eval-file /setup/wp_setup_a48.php
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit( 1 );
}

// 1. Cấu hình chung & Permalink (.htaccess cho Apache)
update_option( 'blogname', 'Vinamilk Shop Demo' );
update_option( 'blogdescription', 'Cửa hàng trực tuyến & Đăng ký tư vấn Vinamilk (Tích hợp Odoo 18 - A4.8)' );
update_option( 'timezone_string', 'Asia/Ho_Chi_Minh' );
update_option( 'permalink_structure', '/%postname%/' );
flush_rewrite_rules( true );

$htaccess_path = ABSPATH . '.htaccess';
$htaccess_rules = <<<'HTACCESS'
# BEGIN WordPress
<IfModule mod_rewrite.c>
RewriteEngine On
RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]
RewriteBase /
RewriteRule ^index\.php$ - [L]
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule . /index.php [L]
</IfModule>
# END WordPress
HTACCESS;
file_put_contents( $htaccess_path, $htaccess_rules . "\n" );

// 2. Cấu hình WooCommerce: VND, mở public Shop (tắt Coming Soon), bật COD & giao hàng miễn phí
if ( class_exists( 'WC_Install' ) ) {
    WC_Install::create_pages();
}

update_option( 'woocommerce_currency', 'VND' );
update_option( 'woocommerce_currency_pos', 'right_space' );
update_option( 'woocommerce_price_thousand_sep', '.' );
update_option( 'woocommerce_price_decimal_sep', ',' );
update_option( 'woocommerce_price_num_decimals', 0 );
update_option( 'woocommerce_default_country', 'VN' );
update_option( 'woocommerce_allowed_countries', 'all' );
update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'woocommerce_store_pages_only', 'no' );
update_option( 'woocommerce_onboarding_profile', array( 'skipped' => true ) );
update_option( 'woocommerce_task_list_hidden', 'yes' );

update_option(
    'woocommerce_cod_settings',
    array(
        'enabled'            => 'yes',
        'title'              => 'Trả tiền mặt khi nhận hàng (COD)',
        'description'        => 'Thanh toán tiền mặt trực tiếp khi nhận sản phẩm Vinamilk.',
        'instructions'       => 'Thanh toán tiền mặt khi nhận hàng (COD).',
        'enable_for_methods' => array(),
        'enable_for_virtual' => 'yes',
    )
);

if ( class_exists( 'WC_Shipping_Zones' ) && class_exists( 'WC_Shipping_Zone' ) ) {
    $zone0 = new WC_Shipping_Zone( 0 );
    $methods = $zone0->get_shipping_methods();
    $has_free = false;
    foreach ( $methods as $m ) {
        if ( $m->id === 'free_shipping' ) {
            $has_free = true;
            break;
        }
    }
    if ( ! $has_free ) {
        $zone0->add_shipping_method( 'free_shipping' );
    }
}

// 3. Tạo 3 sản phẩm sữa Vinamilk khớp SKU & giá với Odoo 18 (vinamilk_crm)
$catalog = array(
    array(
        'sku'   => 'SP001',
        'name'  => 'Sữa tươi tiệt trùng Vinamilk 100% Có đường (Thùng 48x180ml)',
        'price' => '365000',
        'desc'  => 'Sữa tươi tiệt trùng Vinamilk 100% Có đường quy cách thùng 48 hộp x 180ml (Mã SKU đồng bộ Odoo: SP001).',
    ),
    array(
        'sku'   => 'SP002',
        'name'  => 'Sữa tươi tiệt trùng Vinamilk 100% Không đường (Thùng 48x180ml)',
        'price' => '365000',
        'desc'  => 'Sữa tươi tiệt trùng Vinamilk 100% Không đường quy cách thùng 48 hộp x 180ml (Mã SKU đồng bộ Odoo: SP002).',
    ),
    array(
        'sku'   => 'SP003',
        'name'  => 'Sữa tươi tiệt trùng Vinamilk 100% Ít đường (Lốc 4x180ml)',
        'price' => '32000',
        'desc'  => 'Sữa tươi tiệt trùng Vinamilk 100% Ít đường quy cách lốc 4 hộp x 180ml (Mã SKU đồng bộ Odoo: SP003).',
    ),
);

$created_products = array();
foreach ( $catalog as $item ) {
    $existing_id = wc_get_product_id_by_sku( $item['sku'] );
    $product = $existing_id ? wc_get_product( $existing_id ) : new WC_Product_Simple();
    if ( ! $product ) {
        $product = new WC_Product_Simple();
    }
    $product->set_name( $item['name'] );
    $product->set_sku( $item['sku'] );
    $product->set_regular_price( $item['price'] );
    $product->set_price( $item['price'] );
    $product->set_description( $item['desc'] );
    $product->set_short_description( $item['desc'] );
    $product->set_status( 'publish' );
    $product->set_catalog_visibility( 'visible' );
    $product->set_stock_status( 'instock' );
    $pid = $product->save();
    $created_products[ $item['sku'] ] = $pid;
}

// 4. Tạo WooCommerce Webhook: Order created -> http://wp_odoo_bridge:18081/webhook/woo-order
$target_delivery_url = 'http://wp_odoo_bridge:18081/webhook/woo-order';
$webhook_id = 0;
if ( class_exists( 'WC_Data_Store' ) && class_exists( 'WC_Webhook' ) ) {
    $data_store = WC_Data_Store::load( 'webhook' );
    $existing_wh_ids = $data_store->get_webhooks_ids();
    foreach ( $existing_wh_ids as $wh_id ) {
        $wh = wc_get_webhook( $wh_id );
        if ( $wh && $wh->get_delivery_url() === $target_delivery_url && $wh->get_topic() === 'order.created' ) {
            $webhook_id = $wh->get_id();
            $wh->set_status( 'active' );
            $wh->save();
            break;
        }
    }
    if ( ! $webhook_id ) {
        $wh = new WC_Webhook();
        $wh->set_name( 'A4.8 - Đồng bộ Đơn hàng WooCommerce sang Odoo 18' );
        $wh->set_user_id( 1 );
        $wh->set_topic( 'order.created' );
        $wh->set_secret( 'vinamilk_a48_webhook_secret' );
        $wh->set_delivery_url( $target_delivery_url );
        $wh->set_status( 'active' );
        $wh->set_api_version( 'wp_api_v3' );
        $webhook_id = $wh->save();
    }
}

// 5. Tạo biểu mẫu Contact Form 7 & Trang "Đăng ký tư vấn Vinamilk"
$form_title = 'Form đăng ký tư vấn Vinamilk';
$form_template = <<<'CF7'
<label> Họ và tên (bắt buộc)
    [text* ho_ten placeholder "Nguyễn Văn A"] </label>

<label> Số điện thoại (bắt buộc)
    [tel* sdt placeholder "0909123456"] </label>

<label> Email liên hệ (bắt buộc)
    [email* email placeholder "khachhang@example.invalid"] </label>

<label> Nhu cầu tư vấn sản phẩm Vinamilk (bắt buộc)
    [textarea* nhu_cau placeholder "Ví dụ: Tư vấn combo sữa tươi Vinamilk 100% giao định kỳ cho gia đình..."] </label>

[submit "Gửi yêu cầu tư vấn"]
CF7;

$existing_forms = get_posts(
    array(
        'post_type'   => 'wpcf7_contact_form',
        'title'       => $form_title,
        'post_status' => 'any',
        'numberposts' => 1,
    )
);

$cf7_id = 0;
if ( ! empty( $existing_forms ) ) {
    $cf7_id = $existing_forms[0]->ID;
} elseif ( class_exists( 'WPCF7_ContactForm' ) ) {
    $cf7_obj = WPCF7_ContactForm::get_template();
    $cf7_obj->set_title( $form_title );
    $cf7_id = $cf7_obj->save();
}

if ( $cf7_id ) {
    update_post_meta( $cf7_id, '_form', $form_template );
    $messages = get_post_meta( $cf7_id, '_messages', true );
    if ( ! is_array( $messages ) ) {
        $messages = array();
    }
    $messages['mail_sent_ok'] = 'Cảm ơn bạn! Yêu cầu tư vấn Vinamilk đã được ghi nhận và chuyển sang hệ thống CRM Odoo 18.';
    update_post_meta( $cf7_id, '_messages', $messages );
}

$cf7_instance = function_exists( 'wpcf7_contact_form' ) ? wpcf7_contact_form( $cf7_id ) : null;
$shortcode = ( $cf7_instance && method_exists( $cf7_instance, 'shortcode' ) )
    ? $cf7_instance->shortcode()
    : sprintf( '[contact-form-7 id="%d" title="%s"]', $cf7_id, $form_title );
$page_content = "<!-- wp:paragraph -->\n<p>Điền thông tin bên dưới để đội ngũ tư vấn Vinamilk hỗ trợ trực tiếp. Dữ liệu sẽ tự động đồng bộ sang phân hệ <strong>CRM (Lead)</strong> trên Odoo 18.</p>\n<!-- /wp:paragraph -->\n\n<!-- wp:shortcode -->\n" . $shortcode . "\n<!-- /wp:shortcode -->";

$existing_page = get_page_by_path( 'dang-ky-tu-van-vinamilk', OBJECT, 'page' );
$page_args = array(
    'post_title'   => 'Đăng ký tư vấn Vinamilk',
    'post_name'    => 'dang-ky-tu-van-vinamilk',
    'post_content' => $page_content,
    'post_status'  => 'publish',
    'post_type'    => 'page',
    'post_author'  => 1,
);
if ( $existing_page ) {
    $page_args['ID'] = $existing_page->ID;
    $lead_page_id = wp_update_post( $page_args );
} else {
    $lead_page_id = wp_insert_post( $page_args );
}

flush_rewrite_rules( true );

$summary = array(
    'site_url'      => get_option( 'siteurl' ),
    'blogname'      => get_option( 'blogname' ),
    'products'      => $created_products,
    'webhook_id'    => $webhook_id,
    'cf7_id'        => $cf7_id,
    'lead_page_id'  => $lead_page_id,
    'lead_page_url' => get_permalink( $lead_page_id ),
    'shop_url'      => function_exists( 'wc_get_page_permalink' ) ? wc_get_page_permalink( 'shop' ) : home_url( '/shop/' ),
    'checkout_url'  => function_exists( 'wc_get_checkout_url' ) ? wc_get_checkout_url() : home_url( '/checkout/' ),
);

echo 'VINAMILK_WP_SETUP=' . wp_json_encode( $summary, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . PHP_EOL;
