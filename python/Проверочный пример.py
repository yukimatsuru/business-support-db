"""Чтение учебного заёмщика через параметризованный запрос."""
import json
from db_access import borrower
row = borrower(1)
result = {key: str(row[key]) for key in ['borrower_id', 'revenue', 'outstanding', 'risk', 'debt_ratio']}
print(json.dumps(result,ensure_ascii=False,indent=2))
