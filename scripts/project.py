"""Cấu hình dùng chung cho bootstrap và đối soát."""

TZ = "Asia/Ho_Chi_Minh"
XML_MODULE = "vinamilk_import"
READY_KEY = f"{XML_MODULE}.workbook_sha256"
WORKBOOK_NAME = "Du_lieu_CRM_Vinamilk_6_thang.xlsx"
ORDER_SUBJECT = "Trạng thái Excel — "
MODULES = ("crm", "contacts", "sale_management", "mail", "account", "l10n_vn")
CUSTOM_ADDON = "vinamilk_crm_helpdesk"
REPORTING_ADDON = "vinamilk_crm_reporting"
CUSTOM_ADDONS = (CUSTOM_ADDON, REPORTING_ADDON)
ADMINS = (
    ("24521307@gm.uit.edu.vn", "Quản trị dự án 24521307"),
    ("24521215@gm.uit.edu.vn", "Quản trị dự án 24521215"),
    ("24521156@gm.uit.edu.vn", "Quản trị dự án 24521156"),
    ("24521180@gm.uit.edu.vn", "Quản trị dự án 24521180"),
)
MEMBERS = {
    "Phát": "24521307@gm.uit.edu.vn",
    "Nguyên": "24521215@gm.uit.edu.vn",
    "Ngọc": "24521156@gm.uit.edu.vn",
    "Thanh Nguyên": "24521180@gm.uit.edu.vn",
}
STAFF = {
    "Phát": ("phat.sales", "sales"),
    "Ngọc": ("ngoc.sales", "sales"),
    "Nguyên": ("nguyen.cskh", "service"),
    "Thanh Nguyên": ("thanhnguyen.cskh", "service"),
    "Kế toán demo": ("ketoan.invoicing", "invoice"),
}
GROUPS = {
    "admin": ("base.group_system", "sales_team.group_sale_manager", "account.group_account_manager"),
    "sales": ("sales_team.group_sale_salesman",),
    "service": ("base.group_partner_manager",),
    "invoice": ("account.group_account_invoice",),
}
STAGES = (
    ("Tiếp nhận", "crm.stage_lead1"),
    ("Xác định nhu cầu", "crm.stage_lead2"),
    ("Tư vấn", None),
    ("Báo giá", "crm.stage_lead3"),
    ("Thương lượng", None),
    ("Thành công", "crm.stage_lead4"),
)
ORDER_STATES = {
    "Báo giá": "draft",
    "Đã gửi báo giá": "sent",
    "Đơn bán hàng": "sale",
    "Hoàn tất": "sale",
    "Đã hủy": "cancel",
}
COUNTS = {
    "product": 18, "contact": 40, "lead": 25, "order": 72,
    "line": 90, "complaint": 14, "activity": 36,
}
LEAD_COUNTS = {"Thành công": 13, "Thất bại": 5}
ORDER_LINES = {"Báo giá": 2, "Đã gửi báo giá": 3, "Đơn bán hàng": 10, "Hoàn tất": 70, "Đã hủy": 5}
TEAMS = {
    "Team KH VIP & Doanh nghiệp": (32, 36483000),
    "Team Bán hàng Online": (37, 13610000),
    "Team Cửa hàng Trực tiếp": (21, 8672000),
}
REVENUE = 58765000
