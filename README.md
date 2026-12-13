# HK Water Quality AI

Ứng dụng desktop cục bộ để xem dữ liệu chất lượng nước, ghi số đo, chạy các model hiện có, lưu kết quả vào PostgreSQL và xem lịch sử. PyGame gọi FastAPI qua HTTP; PostgreSQL chạy bằng Docker Desktop.

## Chạy trên Windows

Yêu cầu: Windows 10/11, Python 3.13, Docker Desktop bật Linux containers, khoảng 2 GB RAM khả dụng ngoài hệ điều hành và quyền tạo kết nối localhost.

Mở PowerShell tại thư mục dự án:

```powershell
# Chỉ tạo venv nếu chưa có; không tạo lại khi ứng dụng/backend còn chạy.
if (-not (Test-Path .\venv\Scripts\python.exe)) { py -3.13 -m venv .\venv }
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
# Notebook và thư viện vẽ biểu đồ, không cần để chạy ứng dụng:
# .\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Các file `.joblib` không nằm trong Git. Máy vừa clone phải sinh chúng trước khi mở ứng dụng. Ba lệnh sau ghi model vào `models/saved/`:

```powershell
.\venv\Scripts\python.exe scripts/train_hk_temporal.py
.\venv\Scripts\python.exe scripts/train_product_models.py
.\venv\Scripts\python.exe scripts/train_sensor_classifiers.py
```

- `train_hk_temporal.py` ghi `models/saved/random_forest_hk_temporal_split.joblib` và các CSV trong `reports/hk_temporal_split/`. Seed 42, 200 cây, `max_features=sqrt`, train đến hết 2019.
- `train_product_models.py` ghi bộ phân loại đủ chỉ tiêu và các bộ ước lượng hàu, cá giò vào `models/saved/product/`.
- `train_sensor_classifiers.py` ghi thêm hai bộ phân loại bốn cảm biến vào cùng thư mục đó và cập nhật `manifest.json`.

Sau đó mới khởi động:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_product.ps1
```

Lần chạy đầu sẽ tự tạo `.env` với mật khẩu PostgreSQL ngẫu nhiên, tải image PostgreSQL 16, tạo container và volume Docker, khởi tạo bảng/danh sách trạm/model rồi mở backend và PyGame. Không commit `.env`. Script chỉ mở cửa sổ desktop khi health báo database đã kết nối và đã nạp ít nhất 3 model. Nếu thiếu `.joblib`, chạy lại ba lệnh huấn luyện ở trên.

Sau khi chạy:

- Desktop app: cửa sổ PyGame.
- API và Swagger: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
- Health: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health).
- PostgreSQL: `127.0.0.1:5432`; database `water_quality`.

Dừng backend/frontend mà vẫn giữ database đang chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop_product.ps1
```

Dừng cả PostgreSQL nhưng giữ nguyên volume và dữ liệu:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop_product.ps1 -StopDatabase
```

Khởi động thủ công từng phần nếu cần:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_database.ps1
.\venv\Scripts\python.exe -m backend.app.database.init_db
powershell -ExecutionPolicy Bypass -File .\scripts\run_backend.ps1
```

Mở cửa sổ PowerShell thứ hai để chạy `scripts/run_frontend.ps1`.

## Các chức năng

- **Tổng quan:** thống kê thật từ HK CSV và số bản ghi đã lưu trong database.
- **Nhập sensor:** lưu dữ liệu đầu vào riêng, cho nhập trạm và thời điểm đo; không tự điền trường bị bỏ trống.
- **Bổ sung dữ liệu:** RF regressor ước lượng TSS/NH3/BOD5 cho Oyster hoặc TSS/NH4/Phosphate cho Cobia từ bốn chỉ tiêu đầu vào. Mỗi ước lượng mang provenance `ai_imputed` và có MAE/RMSE/R² từ thử nghiệm artificial missing.
- **Phân loại:** HK dùng pipeline Random Forest đã lưu. Hàu/cá giò mặc định nhận 4 sensor; ứng dụng chạy classifier sàng lọc sơ bộ và ước lượng thêm ba chỉ tiêu có model imputation. Có thể chuyển sang chế độ đủ chỉ tiêu. Benchmark 4 sensor đạt Macro F1 khoảng 0,76, chưa được xác thực ngoài hiện trường.
- **Dự báo:** baseline monthly last value hoặc seasonal naive cho sáu chỉ tiêu HK, chọn theo validation 2018–2020, đánh giá cuối trên origin 2021–2024 và forecast tối đa ba tháng.
- **Lịch sử:** lọc sensor records theo trạm và khoảng ngày; xem imputation, classification, forecast và tải CSV sensor records.
- **Hiệu năng:** đọc metrics, confusion matrix và feature importance trực tiếp từ báo cáo CSV đã tạo.
- **Giới thiệu/cài đặt:** trạng thái backend/database/model và các giới hạn dữ liệu.

## API chính

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/api/v1/health` | Backend, PostgreSQL và model status |
| GET | `/api/v1/dashboard` | Thống kê dữ liệu và lịch sử ứng dụng |
| GET | `/api/v1/stations` | Danh sách trạm HK đã seed |
| GET | `/api/v1/models` | Feature schema, nhãn, model version và provenance |
| GET | `/api/v1/metrics` | Báo cáo model/forecast đã lưu |
| POST | `/api/v1/sensor/records` | Lưu giá trị đo đầu vào |
| POST | `/api/v1/sensor/complete` | Imputation Oyster/Cobia |
| POST | `/api/v1/predictions/{species}` | Classification `hk`, `oyster` hoặc `cobia` |
| POST | `/api/v1/monitoring/analyze` | Oyster/Cobia ở chế độ 4 sensor: phân loại và imputation. Chế độ đủ chỉ tiêu chỉ phân loại. HK không nhận `sensor_only` |
| POST | `/api/v1/forecast` | Dự báo 1–3 tháng cho trạm HK |
| GET | `/api/v1/records` | Lịch sử sensor và classification/imputation liên quan |
| GET | `/api/v1/records/export.csv` | Xuất sensor records CSV |
| GET | `/api/v1/forecasts` | Lịch sử forecast |

Ví dụ yêu cầu classification (dùng **tất cả** feature do `/api/v1/models` trả về; ví dụ ngắn này chỉ minh họa định dạng):

```json
{
  "species": "hk",
  "station": "YOUR_HK_STATION",
  "values": {
    "Unionised Ammonia (mg/L)": 0.002,
    "Temperature (°C)": 24.0,
    "Suspended Solids (mg/L)": 10.0,
    "Secchi Disc Depth (M)": 4.0,
    "Salinity (psu)": 32.0,
    "pH": 8.0,
    "Orthophosphate Phosphorus (mg/L)": 0.02,
    "Faecal Coliforms (cfu/100mL)": 100.0,
    "Dissolved Oxygen (mg/L)": 6.0,
    "5-day Biochemical Oxygen Demand (mg/L)": 1.0,
    "Depth": "Surface Water"
  }
}
```

## Mô hình và dữ liệu

### HK

Dataset gốc: `data/raw/hk/HK-dataset-final.csv`; 96.094 quan sát, 94 trạm nước, 1986–2024. `Evaluation_Label` được suy ra hoàn toàn từ `Final_Score`: dưới 0,6 là Không nuôi được, từ 0,6 đến dưới 0,8 là Trung tính, từ 0,8 trở lên là Nuôi được. Vì vậy `Final_Score` và `Sample No` không nằm trong feature. API nạp model temporal tại `models/saved/random_forest_hk_temporal_split.joblib`, train đến hết 2019 bằng `scripts/train_hk_temporal.py`. File `.joblib` nằm trên máy chạy ứng dụng, không nằm trong Git. Màn hiệu năng đọc importance và kết quả theo năm của đúng model này. Lịch sử đầy đủ nằm trong CSV; lần khởi tạo database chỉ seed danh sách trạm và model metadata, không nhân bản 96 nghìn hàng vào PostgreSQL.

### Oyster và Cobia

Mỗi loài dùng file train/test riêng, không gộp với HK hoặc loài kia. Các file là dữ liệu tăng cường theo luật:

- Hàu: `data/raw/oyster/data_aug_full_rule_50k_train.csv` và `data/raw/oyster/data_aug_full_rule_50k_test(1).csv`
- Cá giò: `data/raw/cobia/data_aug_full_rule_50k_train(1).csv` và `data/raw/cobia/data_aug_full_rule_50k_test(2).csv`

Classifier loại `score_overall` khỏi input vì quan hệ gần với label. Test Macro F1 xấp xỉ 0,9992 (Oyster) và 0,9998 (Cobia), nhưng đây chỉ là khả năng tái tạo nhãn benchmark, không phải độ chính xác hiện trường. Cobia test có 14 duplicate rows; báo cáo giữ đúng file test đã cung cấp.

Imputation đánh giá artificial missing trên file test tách riêng và so với median baseline. Các model cải thiện MAE trên từng target trong bộ benchmark hiện có, nhưng chưa được xác thực bằng sensor field data.

Classifier sensor-only dùng bốn cột sensor chung. Test Macro F1 là 0,760 cho Oyster và 0,751 cho Cobia trên test split tăng cường; chỉ nên dùng để sàng lọc sơ bộ. Chế độ đủ chỉ tiêu vẫn có sẵn khi người dùng có các phép đo còn lại.

### Forecasting

Dữ liệu được gom median theo trạm/tháng; không tạo số đo cho tháng trống. Thời gian thiếu giữa các phép đo và mạng lưới trạm có thể ảnh hưởng khả năng áp dụng. Dataset dừng năm 2024 nên ứng dụng cảnh báo mọi forecast như dự báo tiếp từ mốc lịch sử, không phải nowcast thời gian thực. MAE/RMSE/R² final-test hiển thị theo từng horizon; một số R² âm và được cảnh báo. Không có prediction interval.

## Tái tạo và báo cáo

Ba lệnh sinh `.joblib` nằm ở mục **Chạy trên Windows**, trước `start_product.ps1`. Hai lệnh dưới đây không tạo model phân loại. Lệnh dự báo ghi chỉ số và manifest. Lệnh test kiểm tra API và luật đầu vào. Test nạp model hàu cần các file `.joblib` vừa được sinh trên máy.

```powershell
.\venv\Scripts\python.exe scripts/evaluate_hk_forecasting.py
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

`train_hk_temporal.py` dùng seed 42, 200 cây, `max_features=sqrt`. Nhãn `Evaluation_Label` là ngưỡng của `Final_Score` (`<0.6`, `0.6–0.8`, `≥0.8`), không phải nhãn chuyên gia gán tay. `Final_Score` không được đưa vào model. Kết quả model hàu và cá giò nằm ở `reports/product_models/`. Kết quả dự báo nằm ở `reports/hk_forecasting/`. Git theo dõi manifest JSON, không theo dõi file `.joblib`.

## Database

- Compose: `docker-compose.yml`.
- Schema SQL tham khảo: `database/schema.sql`.
- ORM: `backend/app/database/models.py`.
- Khởi tạo và seed: `backend/app/database/init_db.py`.
- Volume bền vững: `hk_water_quality_postgres`.
- Chỉ bind cổng PostgreSQL trên localhost; ứng dụng không bật auth và không dành cho triển khai công khai.

## Cấu trúc chính

```text
backend/app/          FastAPI, schemas, services, SQLAlchemy
database/             PostgreSQL schema
frontend/             PyGame screens, widgets, asynchronous API client
models/saved/         Model .joblib local và manifest JSON
reports/              CSV metrics mà màn hiệu năng và cảnh báo dự báo đọc
scripts/              Train/evaluate, start/stop Windows
src/forecasting/      Dự báo tháng cho trạm HK, được API gọi
src/data/hk_schema.py Ngưỡng nhãn Hong Kong và danh sách cột dùng chung
tests/                Kiểm tra API, luật nhãn và luật từ chối đầu vào
```
