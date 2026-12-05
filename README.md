# boc — bóc 1 web tĩnh + test chỗ hở

Repo này để chạy bộ bóc **trên GitHub** (Actions hoặc Codespaces), không cần cài gì trên máy.

## Trong repo có gì

| File | Việc |
|---|---|
| `boc.sh` | entry point, chạy 1 lệnh là xong |
| `boc.py` | tải HTML + toàn bộ JS, format JS, bóc sourcemap, săn key, gom endpoint ẩn |
| `unmap.py` | khôi phục source TypeScript gốc nếu site để `.js.map` public |
| `probe.py` | test: Supabase RLS / liệt kê bảng / RPC / Firebase rules / CORS / IDOR / decode JWT |
| `webkey-recon.sh` | bản nhẹ, chỉ thu thập, 30 giây, output thô |
| `.github/workflows/boc.yml` | workflow bấm nút là chạy, chạy xong tải artifact |

---

## Cách 1 — GitHub Actions (bấm nút, không cần terminal)

### Setup 1 lần

```bash
git init
git add .
git commit -m "boc"
git branch -M main
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```

> ⚠️ **Bắt buộc push lên nhánh mặc định (`main`)**. Nếu file `boc.yml` chỉ nằm ở nhánh khác thì tab Actions **không hiện** workflow, bấm không được.
> Nên để repo **private**.

### Chạy

1. Vào repo → tab **Actions**
2. Cột trái chọn **BOC** → nút **Run workflow** (bên phải)
3. Điền:
   - `target`: `https://webkey.pages.dev/`
   - `mode`:
     - `safe` — chỉ đọc (mặc định, chạy cái này trước)
     - `active` — thêm test ghi / IDOR / RPC / race
     - `recon` — bản nhẹ 30s, chỉ liệt kê JS + endpoint
   - `depth`: `2` (để nguyên)
4. **Run workflow** → đợi 1–3 phút
5. Kết quả:
   - Trang run có phần **Summary** — report.md in thẳng ra đây, đọc luôn không cần tải
   - Cuối trang có **Artifacts** → tải `boc-out-safe-<n>.zip` → giải nén ra `out/`

### Lấy kết quả nhanh

Artifact là file zip, bên trong:

```
out/report.md          <- mở cái này trước
out/findings.json      <- data thô
out/js_pretty/         <- JS đã format, đọc được
out/src/               <- source TypeScript gốc (nếu có .map)
out/endpoints_raw.txt  <- endpoint gom được
out/run.log            <- log đầy đủ
```

---

## Cách 2 — GitHub Codespaces (khuyến nghị nếu Actions bị chặn)

Codespaces là **máy Linux thật**, có terminal, có mạng riêng, xem được output realtime, chạy được cả `--active`.

1. Repo → nút xanh **Code** → tab **Codespaces** → **Create codespace on main**
2. Đợi ~1 phút nó build xong, hiện terminal
3. Chạy:

```bash
./boc.sh https://webkey.pages.dev/          # chỉ đọc
./boc.sh https://webkey.pages.dev/ --active # thêm test ghi/IDOR/RPC
```

4. File nằm trong `out/`. Tải về: chuột phải file trong cây thư mục bên trái → **Download**, hoặc kéo cả folder `out` vào panel Explorer rồi Download.

Codespaces free tier: **60 giờ/tháng** cho tài khoản cá nhân — thừa sức.

---

## Cách 3 — GitHub + Colab / Gitpod

Repo public thì mở trực tiếp bằng URL:

```
https://colab.research.google.com/github/<user>/<repo>/blob/main/boc.ipynb
https://gitpod.io/#https://github.com/<user>/<repo>
```

Gitpod cũng là máy Linux thật, có terminal, chạy y như Codespaces.

---

## Nên chọn cái nào

| Tình huống | Dùng |
|---|---|
| Muốn bấm 1 nút, không đụng terminal | **Actions**, mode `safe` |
| Actions trả 403 / 1020 / Cloudflare challenge | **Codespaces** (IP khác, thật hơn) |
| Cần chạy `--active`, cần xem output realtime | **Codespaces** |
| Chỉ muốn xem nó xài Supabase hay API tự viết | **Actions**, mode `recon` |

---

## Lưu ý kỹ thuật

- **IP của runner**: Actions chạy trên hạ tầng Azure của GitHub. `*.pages.dev` là Cloudflare Pages nên thường trả 200 bình thường; nếu bị `403` / `1020` / challenge thì đổi sang Codespaces, IP khác, tỉ lệ qua cao hơn.
- **Không cần `pip install`**: toàn bộ dùng stdlib Python 3.
- **Tiến trình chạy thất bại vẫn có file**: workflow dùng `|| true` + `if: always()` để artifact luôn được upload, kể cả khi probe.py lỗi giữa đường — log vẫn còn trong `out/run.log`.
- **Thời gian**: `safe` ~1–3 phút, `active` ~3–8 phút tuỳ số endpoint.
- **Private repo**: workflow chạy trên repo private vẫn xem được artifact và summary bình thường.

---

## Chạy local (không qua GitHub)

```bash
unzip boc.zip && cd boc
./boc.sh https://webkey.pages.dev/
./boc.sh https://webkey.pages.dev/ --active
```

Cần `bash` + `python3`. Linux / macOS / WSL đều chạy.
