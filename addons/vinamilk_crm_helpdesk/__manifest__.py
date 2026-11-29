{
    "name": "Vinamilk CRM và Helpdesk",
    "version": "18.0.1.0.0",
    "summary": "Quy trình khiếu nại và chăm sóc khách của đồ án EC213",
    "author": "Vinamilk Shop EC213",
    "license": "AGPL-3",
    "depends": ["helpdesk_mgmt_sale", "crm", "contacts", "sale_management"],
    "data": [
        "security/order_access.xml",
        "data/complaint.xml",
        "data/contact_activity.xml",
        "views/helpdesk_views.xml",
    ],
    "installable": True,
}
