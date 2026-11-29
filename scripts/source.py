"""Kiểm tra Excel và ảnh trước khi tạo hoặc ghi cơ sở dữ liệu."""

import argparse
import hashlib
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path, PurePosixPath

from openpyxl import load_workbook
from PIL import Image

from project import COUNTS, LEAD_COUNTS, ORDER_LINES, ORDER_STATES, REVENUE, STAFF, STAGES, TEAMS


PRODUCTS = "Sản phẩm"
CONTACTS = "Khách hàng"
LEADS = "Lead"
ORDERS = "Đơn hàng"
COMPLAINTS = "Khiếu nại"
ACTIVITIES = "Hoạt động CSKH"
SUMMARY = "Tổng hợp_6_Tháng"
HEADERS = {
    PRODUCTS: ("Mã SP", "Tên sản phẩm", "Danh mục", "Giá bán", "Giá vốn", "Đơn vị tính", "Ảnh"),
    CONTACTS: ("Mã KH", "Họ tên", "SĐT", "Email", "Địa chỉ", "Nhóm khách hàng"),
    LEADS: ("Khách hàng", "Nhu cầu", "Nguồn tiếp cận", "Doanh thu dự kiến", "Trạng thái",
            "Mã Lead", "Mã KH (nếu có)", "Ngày tiếp nhận", "Nhân viên phụ trách"),
    ORDERS: ("Mã đơn", "Mã KH", "Mã SP", "Số lượng", "Ngày mua", "Đơn giá", "Trạng thái",
             "Thành tiền", "Nhân viên bán hàng", "Sales Team", "Ghi chú / Lý do từ chối"),
    COMPLAINTS: ("Mã KH", "Mã đơn", "Nội dung khiếu nại", "Ngày tiếp nhận", "Mức độ ưu tiên",
                 "Trạng thái", "Mã khiếu nại", "Kênh tiếp nhận", "Loại khiếu nại", "Hạn xử lý",
                 "Nhân viên phụ trách", "Kết quả xử lý"),
    ACTIVITIES: ("Mã KH", "Loại hoạt động", "Ngày thực hiện", "Thời gian xử lý (phút)",
                 "Chi phí phục vụ (VNĐ)", "Mã hoạt động", "Nhân viên thực hiện", "Ghi chú / Kết quả"),
}
KEYS = {
    PRODUCTS: ("Mã SP", "SP"), CONTACTS: ("Mã KH", "KH"), LEADS: ("Mã Lead", "LD"),
    ORDERS: ("Mã đơn", "DH"), COMPLAINTS: ("Mã khiếu nại", "KN"),
    ACTIVITIES: ("Mã hoạt động", "CS"),
}
DATES = {"Ngày tiếp nhận", "Ngày mua", "Hạn xử lý", "Ngày thực hiện"}
NUMBERS = {"Giá bán", "Giá vốn", "Doanh thu dự kiến", "Số lượng", "Đơn giá",
           "Thời gian xử lý (phút)", "Chi phí phục vụ (VNĐ)"}
OPTIONAL = {"Mã KH (nếu có)", "Ghi chú / Lý do từ chối"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


class SourceError(ValueError):
    pass


def require(condition, location, reason):
    if not condition:
        raise SourceError(f"{location} — {reason}")


def location(path, sheet, row):
    key, _ = KEYS[sheet]
    return f"{path} / {sheet} / dòng {row['_row']} ({row.get(key) or 'chưa có mã'})"


def read_rows(book, path, sheet):
    headers = HEADERS[sheet]
    rows = book[sheet].iter_rows(values_only=True)
    actual = next(rows, ())
    require(actual[:len(headers)] == headers, f"{path} / {sheet}", f"sai cột, cần {headers}")
    key, prefix = KEYS[sheet]
    seen = set()
    result = []
    for number, values in enumerate(rows, 2):
        if not any(value is not None and value != "" for value in values):
            continue
        row = dict(zip(headers, values))
        row["_row"] = number
        where = location(path, sheet, row)
        for title in headers:
            value = row[title]
            if title == "Thành tiền":
                continue
            if title in DATES:
                require(isinstance(value, datetime), where, f"{title} phải là ngày Excel")
            elif title in NUMBERS:
                require(type(value) in (int, float), where, f"{title} phải là số")
                value = Decimal(str(value))
                require(value.is_finite() and value >= 0, where, f"{title} phải hữu hạn và không âm")
                row[title] = value
            else:
                if title in OPTIONAL and value is None:
                    value = ""
                require(isinstance(value, str), where, f"{title} phải là văn bản")
                row[title] = value.strip()
                require(row[title] or title in OPTIONAL, where, f"thiếu {title}")
        code = row[key]
        require(re.fullmatch(f"{prefix}[0-9]+", code), where, f"mã {key} sai định dạng")
        require(sheet == ORDERS or code not in seen, where, f"trùng mã {key}")
        seen.add(code)
        result.append(row)
    return result


def read_image(row, path, images, files):
    where = location(path, PRODUCTS, row)
    source = PurePosixPath(row["Ảnh"].replace("\\", "/"))
    code = row["Mã SP"]
    require(not source.is_absolute() and ".." not in source.parts and
            source.suffix.lower() in IMAGE_EXTENSIONS, where, "đường dẫn ảnh không hợp lệ")
    require(re.match(rf"{code}(?:[_-]|$)", source.stem, re.I), where, "mã trong tên ảnh Excel sai")
    exact = images.joinpath(*source.parts[1:]) if source.parts[0].lower() == "images" else images / source
    if exact.is_file():
        chosen = exact
    else:
        number = int(code[2:])
        matches = [candidate for candidate in files if re.fullmatch(
            rf"SP0*{number}(?:[_-].*)?", candidate.stem, re.I
        )]
        require(len(matches) == 1, where,
                f"cần đúng một ảnh cho {source.name} trong {images}; tìm thấy {len(matches)}")
        chosen = matches[0]
    try:
        require(chosen.resolve().is_relative_to(images.resolve()), where, "ảnh nằm ngoài mount")
        blob = chosen.read_bytes()
        with Image.open(BytesIO(blob)) as image:
            image.verify()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise SourceError(f"{where} — ảnh lỗi {chosen.name}: {exc}") from exc
    return blob, chosen != exact


class Source:
    def __init__(self, path, images):
        self.path = Path(path)
        images = Path(images)
        require(self.path.is_file(), self.path, "cần tệp Excel; kiểm tra EXCEL_PATH")
        require(images.is_dir(), images, "cần thư mục ảnh; kiểm tra IMAGES_PATH")
        try:
            self.workbook = self.path.read_bytes()
            book = load_workbook(BytesIO(self.workbook), read_only=True)
            cached = load_workbook(BytesIO(self.workbook), read_only=True, data_only=True)
        except Exception as exc:
            raise SourceError(f"{self.path} — không đọc được workbook: {exc}") from exc

        try:
            for sheet in (*HEADERS, SUMMARY):
                require(sheet in book.sheetnames, self.path, f"thiếu sheet {sheet}")
            self.rows = {sheet: read_rows(book, self.path, sheet) for sheet in HEADERS}
            self.orders = defaultdict(list)
            self.cache_missing = 0
            self.validate_references(cached)
            self.validate_totals(book[SUMMARY], cached[SUMMARY])
            self.images = {}
            self.image_fallbacks = 0
            files = [f for f in images.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS]
            for row in self.rows[PRODUCTS]:
                blob, used_fallback = read_image(row, self.path, images, files)
                self.images[row["Mã SP"]] = blob
                self.image_fallbacks += used_fallback
        finally:
            book.close()
            cached.close()

    def validate_references(self, cached):
        rows = self.rows
        customers = {row["Mã KH"] for row in rows[CONTACTS]}
        products = {row["Mã SP"] for row in rows[PRODUCTS]}
        for row in rows[LEADS]:
            where = location(self.path, LEADS, row)
            code = row["Mã KH (nếu có)"]
            require(not code or code in customers, where, f"không có khách {code}")
            require(row["Trạng thái"] in {label for label, _ in STAGES} | {"Thất bại"}, where,
                    "trạng thái Lead không được hỗ trợ")
        cached_amounts = {
            i: values[0] for i, values in enumerate(
                cached[ORDERS].iter_rows(min_col=8, max_col=8, values_only=True), 1)
        }
        for row in rows[ORDERS]:
            where = location(self.path, ORDERS, row)
            require(row["Mã KH"] in customers, where, f"không có khách {row['Mã KH']}")
            require(row["Mã SP"] in products, where, f"không có sản phẩm {row['Mã SP']}")
            require(row["Trạng thái"] in ORDER_STATES, where, "trạng thái đơn không được hỗ trợ")
            require(row["Sales Team"] in TEAMS, where, "Sales Team ngoài phạm vi bộ dữ liệu")
            require(row["Số lượng"] > 0, where, "số lượng phải lớn hơn 0")
            number = row["_row"]
            formula = row["Thành tiền"]
            amount = row["Số lượng"] * row["Đơn giá"]
            if isinstance(formula, str):
                normalized = formula.upper().replace("$", "").replace(" ", "")
                require(normalized in (f"=D{number}*F{number}", f"=F{number}*D{number}"),
                        where, "công thức Thành tiền không khớp Số lượng × Đơn giá")
            else:
                require(type(formula) in (int, float) and Decimal(str(formula)) == amount,
                        where, "Thành tiền phải khớp Số lượng × Đơn giá")
            cache = cached_amounts.get(number)
            if cache is not None:
                require(type(cache) in (int, float) and Decimal(str(cache)) == amount, where,
                        "cache Thành tiền lệch Số lượng × Đơn giá")
            else:
                self.cache_missing += 1
            row["_amount"] = amount
            order = self.orders[row["Mã đơn"]]
            if order:
                for title in ("Mã KH", "Ngày mua", "Trạng thái", "Nhân viên bán hàng",
                              "Sales Team", "Ghi chú / Lý do từ chối"):
                    require(row[title] == order[0][title], where, f"{title} không nhất quán trong đơn")
            order.append(row)
        for row in rows[COMPLAINTS]:
            where = location(self.path, COMPLAINTS, row)
            order = self.orders.get(row["Mã đơn"])
            require(order and order[0]["Mã KH"] == row["Mã KH"], where,
                    f"không tìm thấy đơn {row['Mã đơn']} của khách {row['Mã KH']}")
            require(row["Hạn xử lý"] >= row["Ngày tiếp nhận"], where, "hạn trước ngày tiếp nhận")
        for row in rows[ACTIVITIES]:
            require(row["Mã KH"] in customers, location(self.path, ACTIVITIES, row),
                    f"không có khách {row['Mã KH']}")
        for sheet, column in ((LEADS, "Nhân viên phụ trách"), (ORDERS, "Nhân viên bán hàng"),
                              (COMPLAINTS, "Nhân viên phụ trách"), (ACTIVITIES, "Nhân viên thực hiện")):
            for row in rows[sheet]:
                require(row[column] in STAFF, location(self.path, sheet, row),
                        f"chưa có ánh xạ cho {column}: {row[column]}")

    def validate_totals(self, report, cached):
        rows = self.rows
        for key, sheet in (("product", PRODUCTS), ("contact", CONTACTS), ("lead", LEADS),
                           ("line", ORDERS), ("complaint", COMPLAINTS), ("activity", ACTIVITIES)):
            require(len(rows[sheet]) == COUNTS[key], f"{self.path} / {sheet}",
                    f"cần {COUNTS[key]} dòng, thực tế {len(rows[sheet])}")
        require(len(self.orders) == COUNTS["order"], f"{self.path} / {ORDERS}",
                f"cần {COUNTS['order']} mã đơn, thực tế {len(self.orders)}")
        lead_counts = Counter(row["Trạng thái"] for row in rows[LEADS])
        require(all(lead_counts[state] == count for state, count in LEAD_COUNTS.items()),
                f"{self.path} / {LEADS}", f"lệch số Lead thắng/thua: {lead_counts}")
        states = Counter(row["Trạng thái"] for row in rows[ORDERS])
        teams = Counter(row["Sales Team"] for row in rows[ORDERS])
        team_revenue = Counter()
        status_amounts = Counter()
        for row in rows[ORDERS]:
            status_amounts[row["Trạng thái"]] += row["_amount"]
            if ORDER_STATES[row["Trạng thái"]] == "sale":
                team_revenue[row["Sales Team"]] += row["_amount"]
        self.revenue = sum(team_revenue.values())
        require(states == ORDER_LINES, f"{self.path} / {ORDERS}", f"lệch số dòng theo trạng thái: {states}")
        require(self.revenue == REVENUE, f"{self.path} / {ORDERS}",
                f"doanh thu {self.revenue} khác mốc {REVENUE}")
        require({team: (teams[team], team_revenue[team]) for team in teams} == TEAMS,
                f"{self.path} / {ORDERS}", f"lệch số dòng hoặc doanh thu theo team: {teams}, {team_revenue}")

        expected = {"D11": COUNTS["line"], "E11": REVENUE, "F11": COUNTS["lead"],
                    "G11": COUNTS["complaint"], "H11": COUNTS["activity"]}
        for i in range(15, 20):
            status = report[f"A{i}"].value
            require(status in states, f"{self.path} / {SUMMARY} / A{i}", "thiếu trạng thái đối soát")
            expected[f"B{i}"] = states[status]
            expected[f"D{i}"] = status_amounts[status]
        for i in range(15, 18):
            team = report[f"F{i}"].value
            require(team in teams, f"{self.path} / {SUMMARY} / F{i}", "thiếu sales team đối soát")
            expected[f"G{i}"] = teams[team]
            expected[f"H{i}"] = team_revenue[team]
        for cell, amount in expected.items():
            value = cached[cell].value
            if value is None:
                require(report[cell].data_type == "f", f"{self.path} / {SUMMARY} / {cell}",
                        "thiếu cả công thức và giá trị đối soát")
            else:
                require(value == amount, f"{self.path} / {SUMMARY} / {cell}",
                        f"giá trị {value} khác tổng tính lại {amount}")

    @property
    def digest(self):
        return hashlib.sha256(self.workbook).hexdigest()

    def report(self):
        print(f"Excel đạt đối soát: {COUNTS}, doanh thu {self.revenue:,.0f} VND.")
        print(f"Ảnh theo mã: {self.image_fallbacks}/{len(self.images)}. "
              f"Dòng Thành tiền tính lại do thiếu cache: {self.cache_missing}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("excel", nargs="?", default="/input/source.xlsx")
    parser.add_argument("images", nargs="?", default="/input/images")
    args = parser.parse_args()
    try:
        Source(args.excel, args.images).report()
    except SourceError as exc:
        sys.exit(str(exc))
