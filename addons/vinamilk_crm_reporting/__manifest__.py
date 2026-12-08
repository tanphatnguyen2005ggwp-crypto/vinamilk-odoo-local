{
    "name": "Vinamilk Module Reporting – Báo cáo quản trị CRM",
    "version": "18.0.1.0.0",
    "summary": "Báo cáo quản trị đa chiều: Nguồn lead, Giá trị KH, Chất lượng khiếu nại và Mua lại",
    "author": "Vinamilk Shop EC213",
    "license": "AGPL-3",
    "category": "Sales/CRM",
    "depends": ["vinamilk_crm_helpdesk"],
    "data": [
        "security/decision_report_security.xml",
        "security/ir.model.access.csv",
        "views/decision_report_views.xml",
    ],
    "application": True,
    "installable": True,
}
