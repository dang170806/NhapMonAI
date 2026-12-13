# API reference

FastAPI publishes the request/response schemas in Swagger at `http://127.0.0.1:8000/docs`.

## Requests

### `POST /api/v1/sensor/complete`

```json
{
  "species": "oyster",
  "station": "optional operator-supplied station",
  "values": {"Nhiệt độ nước biển": 27.2, "pH": 8.0, "DO": 6.3, "Độ mặn": 31.0}
}
```

Response separates each measured value (`source: sensor`) from each estimated value (`source: ai_imputed`), includes model ID and artificial-missing metrics, and returns a record ID.

### `POST /api/v1/predictions/{species}`

Use `species` `hk`, `oyster`, or `cobia`. Supply all ordered features from `/api/v1/models`. The HK request must use `input_mode` `full` and `Depth` equal to `Surface Water`, `Middle Water`, or `Bottom Water`. HK rejects `sensor_only`. The API returns the label, class probabilities, model ID, provenance, and record ID.

For Oyster/Cobia, set `input_mode` to `sensor_only` and send the four sensor features returned for that mode by `/api/v1/models`. This selects a separate four-sensor classifier. Evaluation on the existing augmented test splits produced Macro F1 0.760 for Oyster and 0.751 for Cobia, so treat the result as preliminary screening. `input_mode: "full"` is the default and still requires every feature of the full model.

`POST /api/v1/monitoring/analyze` runs imputation only for Oyster/Cobia `sensor_only`. That mode runs the four-sensor classifier together with the three imputation models, and keeps estimates labeled separately from sensor readings. Full-feature requests are classified only; the imputer does not accept the extra laboratory fields. Repeating the same measurement updates the stored classification or imputation instead of inserting another row. pH must be between 0 and 14. A slightly negative value is accepted only when it stays inside that feature's published training minimum.

### `POST /api/v1/forecast`

```json
{"station": "YOUR_HK_STATION", "features": ["Temperature (°C)", "pH"]}
```

`feature` vẫn nhận một tiêu chí và trả về đúng một kết quả ba tháng. `features` nhận danh sách tiêu chí và trả về `results` cùng `errors` cho tiêu chí không đủ lịch sử. Mỗi kết quả gồm ba tháng sau tháng quan trắc cuối của trạm, MAE/RMSE/R² trên kỳ kiểm tra, cảnh báo dữ liệu cũ và cảnh báo khi R² âm.

## Query endpoints

- `GET /api/v1/records?station=...&species=...&start=...&end=...&limit=100&offset=0`
- `GET /api/v1/forecasts?station=...&feature=...&limit=100`
- `GET /api/v1/records/export.csv`
- `GET /api/v1/dashboard`
- `GET /api/v1/metrics`
- `GET /api/v1/health`

Write endpoints require a reachable PostgreSQL database; health and model metadata remain readable when the database is unavailable.

