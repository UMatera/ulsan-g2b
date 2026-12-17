import os
import json
import requests
from datetime import datetime, timedelta, timezone
from collections import defaultdict

SERVICE_KEY = os.environ.get("G2B_API_KEY")
BASE_URL = "https://apis.data.go.kr/1230000/at/ShoppingMallPrdctInfoService/getDlvrReqDtlInfoList"

KST = timezone(timedelta(hours=9))
now_kst = datetime.now(KST)
START_DATE = f"{now_kst.year}0101"
END_DATE = now_kst.strftime("%Y%m%d")
REGION_FILTER = "울산"

def fetch_all_pages():
    if not SERVICE_KEY:
        raise ValueError("G2B_API_KEY 환경변수가 설정되지 않았습니다.")
    items = []
    page_no = 1
    num_of_rows = 100

    while True:
        params = {
            "serviceKey": SERVICE_KEY,
            "pageNo": page_no,
            "numOfRows": num_of_rows,
            "type": "json",
            "inqryDiv": "1",
            "inqryBgnDate": START_DATE,
            "inqryEndDate": END_DATE,
            "dminsttNm": REGION_FILTER,
        }
        resp = requests.get(BASE_URL, params=params, timeout=30)
        if not resp.ok: print("서버 응답:", resp.text)
        resp.raise_for_status()
        data = resp.json()

        body = data.get("response", {}).get("body", {})
        total_count = int(body.get("totalCount", 0))
        page_items = body.get("items", [])

        if isinstance(page_items, dict):
            page_items = page_items.get("item", [])
        if isinstance(page_items, dict):
            page_items = [page_items]
        if not page_items:
            break

        items.extend(page_items)
        print(f"[{page_no}페이지] {len(page_items)}건 수집 (누적 {len(items)} / {total_count})")
        if len(items) >= total_count:
            break
        page_no += 1

    return items

def build_dashboard_json(raw_items):
    company_map = defaultdict(lambda: {
        "업체명": "",
        "net_amount": 0,
        "gross_amount": 0,
        "count": 0,
        "projects_set": set(),
        "location": ""
    })
    recent_records = []

    for row in raw_items:
        name = row.get("corpNm") or row.get("업체명") or "미상"
        inst = row.get("dminsttNm") or row.get("수요기관") or ""
        req_name = row.get("dlvrReqNm") or row.get("납품요구명") or ""
        req_date = str(row.get("dlvrReqRcptDate") or row.get("납품요구일자") or "").replace("-", "")[:8]
        loc = row.get("rgnNm") or row.get("계약상대자 업체소재지") or ""

        qty = float(row.get("prdctQty") or row.get("납품수량") or 0)
        unit_price = float(row.get("prdctUprc") or row.get("납품단가") or 0)
        amt = float(row.get("prdctAmt") or row.get("납품금액") or (qty * unit_price))
        net_amt = float(row.get("incdecAmt") or row.get("납품증감금액") or amt)
        unit = row.get("prdctUnit") or row.get("단위") or "식"

        c = company_map[name]
        c["업체명"] = name
        c["net_amount"] += int(net_amt)
        c["gross_amount"] += int(amt)
        c["count"] += 1
        if req_name:
            c["projects_set"].add(req_name)
        if loc and not c["location"]:
            c["location"] = loc

        recent_records.append({
            "납품요구일자": int(req_date) if req_date.isdigit() else 0,
            "업체명": name,
            "계약상대자 업체소재지": loc,
            "수요기관": inst,
            "납품요구명": req_name,
            "계약단가": f"{int(unit_price):,}",
            "납품단가": int(unit_price),
            "단위": unit,
            "납품수량": int(qty),
            "납품금액": int(amt),
            "납품증감수량": int(qty),
            "납품증감금액": int(net_amt),
            "납품요구번호": row.get("dlvrReqNo", ""),
            "물품분류번호": row.get("prdctClsfcNo", ""),
            "인도조건": row.get("dlvryCndtnNm", ""),
            "납품기한": row.get("dlvrTmlmtDate", ""),
        })

    companies = [{
        "업체명": c["업체명"],
        "net_amount": c["net_amount"],
        "gross_amount": c["gross_amount"],
        "count": c["count"],
        "projects": len(c["projects_set"]),
        "location": c["location"],
    } for c in company_map.values()]

    companies.sort(key=lambda x: x["net_amount"], reverse=True)
    recent_records.sort(key=lambda x: x["납품요구일자"], reverse=True)

    return {
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M:%S"),
        "period": f"{START_DATE[:4]}-{START_DATE[4:6]}-{START_DATE[6:]} ~ {END_DATE[:4]}-{END_DATE[4:6]}-{END_DATE[6:]}",
        "total_count": len(raw_items),
        "companies": companies,
        "recent_records": recent_records,
    }

def main():
    raw_items = fetch_all_pages()
    result = build_dashboard_json(raw_items)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"data.json 저장 완료 (총 {len(raw_items)}건, 업체 {len(result['companies'])}곳)")

if __name__ == "__main__":
    main()
