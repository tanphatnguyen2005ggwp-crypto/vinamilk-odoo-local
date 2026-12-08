#!/bin/sh
set -eu

cd /var/www/html
WP_URL="http://127.0.0.1:18080"

echo "[1/6] Copy mu-plugin vinamilk-odoo-webhook.php..."
mkdir -p /var/www/html/wp-content/mu-plugins
cp /setup/vinamilk-odoo-webhook.php /var/www/html/wp-content/mu-plugins/vinamilk-odoo-webhook.php

echo "[2/6] Initialize WordPress core..."
if ! wp core is-installed --url="$WP_URL"; then
    wp core install \
        --url="$WP_URL" \
        --title="Vinamilk Shop Demo" \
        --admin_user="wp.admin" \
        --admin_password="VinamilkA48@2026" \
        --admin_email="wp.admin@vinamilk-demo.invalid" \
        --skip-email
else
    wp user update wp.admin --user_pass="VinamilkA48@2026" --skip-email --url="$WP_URL" || true
fi

echo "[3/6] Upgrade WordPress core to latest release for plugin compatibility..."
wp core update --url="$WP_URL"
wp core update-db --url="$WP_URL"

echo "[4/6] Set Vietnamese locale..."
wp language core install vi --url="$WP_URL" >/dev/null 2>&1 || true
wp site switch-language vi --url="$WP_URL" >/dev/null 2>&1 || true

echo "[5/6] Install & activate WooCommerce and Contact Form 7..."
wp plugin install woocommerce contact-form-7 --activate --url="$WP_URL"

echo "[6/6] Configure WooCommerce (VND, COD, SP001-SP003, Webhook) & CF7 Lead Form..."
wp eval-file /setup/wp_setup_a48.php --url="$WP_URL"
