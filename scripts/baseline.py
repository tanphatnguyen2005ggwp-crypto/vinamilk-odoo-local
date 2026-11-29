"""In phiên bản module và dấu đối soát của dữ liệu nhập, không xuất khách hàng."""

import hashlib
import json

from project import XML_MODULE
from readback import verify

verify(env)
rows = env["ir.model.data"].search(
    [("module", "=", XML_MODULE)], order="model,name",
)
keys = [(row.model, row.name, row.res_id) for row in rows]
print("Dấu đối soát mã và liên kết nguồn:", hashlib.sha256(json.dumps(keys).encode()).hexdigest())
modules = env["ir.module.module"].search([("state", "=", "installed")], order="name")
for module in modules:
    print(f"{module.name} {module.latest_version}")
