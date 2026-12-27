# Subtitle Sync

Khớp lại thời gian phụ đề tiếng Việt bị lệch (do khác bản phim: Web-DL / BluRay / bản truyền hình, khác FPS, bị cắt hoặc thêm cảnh) dựa trên một file phụ đề tiếng Anh có thời gian chuẩn.

Chương trình **không dịch** và **không so khớp nghĩa** giữa hai ngôn ngữ. Nó tìm các **điểm neo (anchor)** — những mốc thời gian chắc chắn tương ứng nhau ở cả hai file — rồi suy ra cách dịch chuyển thời gian cho toàn bộ file tiếng Việt. Người dùng kiểm chứng, bật/tắt từng neo gợi ý, hoặc tự thêm neo thủ công, và nhìn biểu đồ độ lệch để phát hiện neo sai bằng mắt.

[Python](https://img.shields.io/badge/Python-3.10%2B-blue) [PySide6](https://img.shields.io/badge/GUI-PySide6-green) [License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## Tính năng

- Kéo thả (hoặc bấm để chọn) 2 file `.srt`: tiếng Anh chuẩn giờ và tiếng Việt bị lệch
- Tự động **gợi ý điểm neo** từ số và tên riêng xuất hiện duy nhất ở cả hai file
- Lọc neo nghi ngờ bằng **RANSAC**: neo đáng tin được bật sẵn, neo lạ hiển thị màu xám và tắt sẵn nhưng không bị xoá
- **Neo thủ công**: click 1 dòng tiếng Anh + 1 dòng tiếng Việt tương ứng để tạo neo, neo thủ công không bị mất khi tìm gợi ý lại
- 3 chế độ khớp: từng đoạn (nội suy giữa các neo), trôi FPS (hồi quy tuyến tính), lệch cố định (trung vị)
- **Biểu đồ độ lệch theo thời gian phim** vẽ ngay trong cửa sổ, click vào điểm để nhảy tới neo đó
- Bảng xem trước giờ gốc / giờ sau khi khớp, cập nhật trực tiếp mỗi lần bật/tắt neo
- **Kiểm tra trước khi xuất**: phát hiện lỗi định dạng giờ, chồng lấn, giờ ngược, dòng trống, tốc độ đọc quá nhanh; cho phép tự sửa rồi xuất
- Tự nhận diện encoding `utf-8-sig`, `utf-8`, `cp1258`, `windows-1252`; xuất `utf-8-sig` để tránh lỗi font tiếng Việt trên Windows/TV

## Cài đặt và chạy

```bash
git clone https://github.com/<username>/subtitle-sync.git
cd subtitle-sync
pip install PySide6 numpy
python subtitle_sync_v3.py
```

Yêu cầu Python 3.10 trở lên.

### Đóng gói thành file chạy độc lập

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name SubtitleSync subtitle_sync_v3.py
```

File kết quả nằm ở `dist/SubtitleSync.exe` (Windows) hoặc `dist/SubtitleSync` (Linux/macOS). Lưu ý: PyInstaller đóng gói cho hệ điều hành đang chạy, muốn ra `.exe` thì build trên Windows.

## Cách sử dụng

1. Kéo file phụ đề **tiếng Anh** vào ô trái, file **tiếng Việt** vào ô phải. Nạp đủ 2 file là chương trình tự tìm neo gợi ý.
2. Xem cột **ĐIỂM NEO** bên phải. Mỗi neo hiện token làm căn cứ (ví dụ `1945`, `john`), giờ Việt → giờ Anh, độ lệch, và nội dung hai câu đối chiếu. Đọc hai câu là biết neo đúng hay trùng ngẫu nhiên.
3. Bỏ tick ở cột **Dùng** để tắt neo sai. Click vào một neo để hai bảng phụ đề tự nhảy tới đúng cặp dòng đó.
4. Nếu thiếu neo ở đoạn nào, click 1 dòng tiếng Anh và 1 dòng tiếng Việt tương ứng rồi bấm **➕ Thêm neo từ 2 dòng đang chọn**.
5. Chọn chế độ khớp (mặc định **Từng đoạn**), kiểm tra cột **Giờ sau khớp**, rồi bấm **💾 Xuất .srt**. File xuất mặc định có hậu tố `.synced.srt`.

Mẹo: chỉ cần giữ neo chắc chắn ở đầu, khoảng 1/3, 2/3 và cuối phim là chế độ từng đoạn đã rất chuẩn. Ít neo chắc tốt hơn nhiều neo mà lọt một neo sai, vì neo sai sẽ kéo lệch cả đoạn quanh nó.

## Cách hoạt động

```
file Anh (.srt) ──┐
                  ├─► parse ─► tìm token chung ─► neo ứng viên ─► RANSAC ─► neo gợi ý
file Việt (.srt) ─┘                                                              │
                                          người dùng bật/tắt/thêm neo thủ công ◄─┘
                                                              │
                              align() theo 3 chế độ ─► validate ─► xuất .srt
```

### 1. Parse phụ đề — `parse_srt()`

Đọc file dạng bytes và thử lần lượt các encoding `utf-8-sig → utf-8 → cp1258 → windows-1252` (phụ đề tiếng Việt cũ thường là `cp1258`). Regex `TIME_RE` tách mốc `HH:MM:SS,mmm --> HH:MM:SS,mmm`, thời gian được quy về **giây dạng float** trong dataclass `Sub(start, end, text)`. Toàn bộ thuật toán làm việc trên float giây, chỉ định dạng lại thành chuỗi khi hiển thị/xuất file.

### 2. Tìm neo gợi ý — `tokens()` và `suggest_anchors()`

Hai file khác ngôn ngữ nên không so được nội dung câu. Thứ còn giống nhau giữa hai bản dịch là:

- **Số**: năm, giờ, tiền, số điện thoại — regex `\d[\d.,:]*\d|\d`
- **Tên riêng** viết hoa: regex `\b[A-Z][a-z]{2,}\b`, hạ về chữ thường

Một token chỉ thành neo ứng viên khi nó xuất hiện **đúng 1 lần** trong file tiếng Anh (`len(hits) == 1`), tránh các số lặp lại nhiều lần như `1`, `2`. Mỗi dòng tiếng Việt chỉ giữ tối đa 1 neo.

### 3. Lọc neo nghi ngờ bằng RANSAC

Neo ứng viên vẫn có thể sai do trùng ngẫu nhiên. Chương trình chạy RANSAC 300 vòng: mỗi vòng bốc 2 neo cách nhau ít nhất 60 giây, dựng đường thẳng `t_anh = a·t_viet + b` (chỉ chấp nhận `0.85 < a < 1.15`), đếm số neo nằm trong sai số 1,5 giây quanh đường thẳng đó. Bộ neo đông nhất được coi là đáng tin và **bật sẵn**; phần còn lại **tắt sẵn, hiển thị màu xám** để người dùng tự quyết định, chương trình không tự xoá.

### 4. Khớp thời gian — `align()`

Chỉ dùng các neo đang bật (`enabled=True`):

| Chế độ | Công thức | Khi nào dùng |
|---|---|---|
| Từng đoạn (`piecewise`) | Nội suy tuyến tính `numpy.interp` giữa các neo; ngoài khoảng neo thì giữ độ lệch của neo đầu/cuối | Mặc định. Xử lý được cắt cảnh, quảng cáo, recap vì mỗi đoạn có độ lệch riêng |
| Trôi FPS (`linear`) | Hồi quy `numpy.polyfit`: `t' = a·t + b` | Hai bản khác FPS, ví dụ 23.976 và 25, lệch tăng dần đều |
| Lệch cố định (`fixed`) | `t' = t + median(độ lệch các neo)` | Lệch đều một lượng cố định cả phim, hoặc chỉ có 1 neo |

### 5. Biểu đồ độ lệch — `DeviationChart`

Widget tự vẽ bằng `QPainter` (không dùng thư viện biểu đồ ngoài để đóng gói nhẹ). Trục ngang là thời gian phim, trục dọc là độ lệch `giờ Anh − giờ Việt` (giây), đường cong xanh là độ lệch suy ra từ các neo đang bật.

Cách đọc biểu đồ:

- Đường **nằm ngang**: lệch cố định cả phim
- Đường **dốc đều**: trôi FPS
- Đường **nhảy bậc thang**: tại điểm đó hai bản phim bị cắt/thêm cảnh, đây là hiện tượng thật, giữ nguyên
- **Một điểm nằm xa hẳn đường cong chung**: gần như chắc chắn là neo sai

Ký hiệu: ● xanh lá = neo đang dùng, ○ xám = neo đang tắt, ◆ cam = neo thủ công, vòng đỏ = neo đang chọn. Rê chuột xem chi tiết neo, click vào điểm (bán kính bắt 18px) để chọn neo đó trong bảng.

### 6. Kiểm tra và tự sửa trước khi xuất — `validate_subs()` / `auto_fix()`

| Mức | Kiểm tra |
|---|---|
| Lỗi | Sai định dạng giờ, giờ bắt đầu âm, kết thúc không sau bắt đầu, chồng lấn dòng kế tiếp, sai thứ tự thời gian, dòng trống |
| Cảnh báo | Hiện dưới 0,4s hoặc trên 7s, tốc độ đọc trên 25 ký tự/giây |

Có vấn đề thì hộp thoại hiện danh sách chi tiết và 3 lựa chọn: **Tự sửa rồi xuất** (bỏ dòng trống, kẹp giờ âm về 0, kéo dài dòng quá ngắn, cắt đuôi dòng trước để hết chồng lấn và chừa 40ms khoảng lặng, không đủ chỗ thì đẩy dòng sau), **Vẫn xuất nguyên trạng**, hoặc **Huỷ** để quay lại chỉnh neo.

Lưu ý: tự sửa chỉ chữa triệu chứng. Nếu lỗi chồng lấn dồn hàng loạt ở một đoạn, nguyên nhân thường là một neo sai đang kéo đoạn đó — hãy huỷ xuất, nhìn biểu đồ tìm điểm lệch khỏi đường cong và tắt neo đó.

## Thư viện sử dụng

| Thư viện | Vai trò |
|---|---|
| [PySide6](https://pypi.org/project/PySide6/) | Giao diện Qt: cửa sổ, kéo thả file, bảng, hộp thoại, vẽ biểu đồ bằng `QPainter` |
| [NumPy](https://numpy.org/) | RANSAC, hồi quy tuyến tính `polyfit`, nội suy `interp`, trung vị `median` |
| Thư viện chuẩn | `re` (parse SRT, trích token), `dataclasses` (`Sub`, `Anchor`), `pathlib` (đọc/ghi file) |
| [PyInstaller](https://pyinstaller.org/) *(tuỳ chọn)* | Đóng gói thành file chạy độc lập |

Không dùng thư viện parse phụ đề ngoài; parser tự viết bằng regex nên chương trình chỉ có 2 dependency.

## Cấu trúc chương trình

Toàn bộ nằm trong một file `subtitle_sync_v3.py`:

| Thành phần | Mô tả |
|---|---|
| `Sub`, `Anchor` | Dataclass dữ liệu: dòng phụ đề và điểm neo |
| `parse_srt()` / `write_srt()` / `fmt()` | Đọc, ghi và định dạng thời gian SRT |
| `tokens()` / `suggest_anchors()` | Trích số/tên riêng, sinh neo gợi ý, lọc RANSAC |
| `align()` | Ba chế độ khớp thời gian |
| `validate_subs()` / `auto_fix()` | Kiểm tra và tự sửa trước khi xuất |
| `DropZone` | Ô kéo thả file |
| `DeviationChart` | Biểu đồ độ lệch, tự vẽ bằng `QPainter` |
| `MainWindow` | Cửa sổ chính: 3 cột Anh / Việt / Neo, thanh công cụ, trạng thái |

## Xử lý lỗi thường gặp

### Player báo lỗi `00:00:54,1000 --> ...` (mili-giây 4 chữ số)

Chuẩn SRT chỉ cho phép đúng 3 chữ số mili-giây (`000`–`999`), VSFilter/DirectVobSub sẽ từ chối parse cả file. Nguyên nhân là định dạng giờ tách giây và mili-giây ra làm tròn riêng:

```python
# SAI: 54,9996s -> giây 54, mili-giây round(999,6) = 1000 -> "54,1000"
f"{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"
```

Cách sửa đúng là quy về **tổng mili-giây nguyên** rồi mới tách, để phần làm tròn tự nhớ sang giây:

```python
def fmt(t):
    total_ms = int(round(max(0.0, t) * 1000))
    h, rem = divmod(total_ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
# fmt(54.9996) -> "00:00:55,000"
```

Lỗi này hay gặp nhất ở chế độ **Trôi FPS** vì phép nhân với hệ số `a` tạo ra nhiều số lẻ dài, dễ rơi vào vùng `,9995` trở lên. File đã xuất lỗi thường còn nhiều dòng `,1000` khác rải khắp file (player chỉ báo dòng đầu tiên), nên hãy xuất lại thay vì sửa tay từng dòng.

### Ít hoặc không có neo gợi ý

Phim ít số và tên riêng (phim hoạt hình, phim ít thoại) thì token chung rất ít. Cách xử lý: thêm **neo thủ công** ở đầu, giữa và cuối phim — chỉ cần 3–4 neo là đủ khớp. Nếu chỉ có đúng 1 neo, chương trình tự chuyển về chế độ lệch cố định.

### Khớp xong vẫn lệch một đoạn

Thường do một neo sai đang bật, hoặc hai bản phim cắt cảnh ở đoạn đó mà chưa có neo bao quanh điểm cắt. Nhìn biểu đồ độ lệch: tắt điểm nằm xa đường cong, và/hoặc thêm neo thủ công ngay trước và sau điểm cắt, dùng chế độ **Từng đoạn**.

### Phụ đề tiếng Việt bị lỗi font (mojibake)

File nguồn có thể là encoding lạ ngoài danh sách tự nhận diện. Mở file bằng Notepad/VS Code, lưu lại dạng UTF-8 rồi nạp lại. File xuất ra luôn là `utf-8-sig`.

### Kéo thả không nhận file

Chỉ nhận file đuôi `.srt`. File `.ass`/`.vtt` cần chuyển sang `.srt` trước (ví dụ bằng Subtitle Edit hoặc ffmpeg: `ffmpeg -i input.ass output.srt`).

### Lỗi khi đóng gói / chạy file đóng gói

- Build trên hệ điều hành nào thì chạy hệ đó; file build trên Linux không chạy trên Windows.
- Nếu antivirus chặn file `--onefile`, thử build `--onedir` rồi nén thư mục `dist/SubtitleSync` để phát hành.
- Thiếu thư viện khi chạy từ source: `pip install PySide6 numpy` trong đúng môi trường Python đang dùng.

## Hạn chế và hướng phát triển

- Chỉ hỗ trợ `.srt`; chưa hỗ trợ `.ass`/`.vtt` trực tiếp
- Neo gợi ý phụ thuộc vào số/tên riêng, phim ít token chung phải dựa vào neo thủ công
- Chưa lưu/tải lại bộ neo đã chọn (dự kiến: file `.json` cạnh phụ đề)
- Chưa khớp theo audio (dự kiến: trích sóng âm bằng ffmpeg, phát hiện khoảng lặng thoại, hoặc dùng Whisper tạo mốc chuẩn)
- Chưa xử lý hàng loạt nhiều tập phim

## Giấy phép

MIT
