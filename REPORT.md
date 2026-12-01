# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Đoàn Sỹ Hưng · **MSSV:** 2A202603990 · **Provider / model:** `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`

## 0. Đọc repo

1. **Công bằng:** mọi hệ thống gọi chung `llm.chat()`; 5 hệ thống có truy hồi dùng chung `generate()` (cùng prompt, model strong, `max_tokens`), chỉ ngữ cảnh khác nhau. **Token song song:** mỗi worker của `imap` đếm trong `Usage` riêng của thread, xong thì cộng (có lock) vào bộ đếm của thread gọi.
2. **Metadata:** `url, title, section, prev, next, links, symbols`. `links` → cạnh `LINKS_TO` và tool `follow_links`; `next` → cạnh `NEXT` và `follow_links`; `symbols` → node API, cạnh `MENTIONS`, `MEMBER_OF`; `prev` không được dùng.
3. **Loại câu:** single_hop 13, multi_hop 4, cross_component 3, aggregation 2, unanswerable 2, conflict 1. **Dự đoán:** flat thua ở conflict, multi_hop, aggregation vì cần ghép nhiều trang (ghi sau khi chạy Part 1–6).

## 1. Khám phá corpus

| Section | Trang | Section | Trang | Section | Trang |
|---|---|---|---|---|---|
| timeline-js | 24 | installing | 10 | about | 5 |
| timeline-react | 21 | basics | 8 | graph-nexus | 3 |
| examples | 13 | best-practices | 7 | site | 1 |
| features | 12 | integrations | 6 | **Tổng** | **110** |

Dài nhất `timeline-js-api` (41.246 ký tự), ngắn nhất `examples-teammessages` (105). **Gần trùng** (Jaccard shingle 5 từ, ngưỡng 0,5): **17 cặp, 34 trang**, 16 cặp là `timeline-js` ↔ `timeline-react` cùng tên (cao nhất 0,98). **Top symbol:** `Chart.load` 12 trang, `Chart.layout` 10, `Chart.foreground` 8; 76/110 trang không có symbol.

**Nhận xét:** (1) **trùng lặp**: 31% số trang có bản gần trùng, hai bản có thể cùng chiếm chỗ trong top-k; (2) **rải nhiều trang**: 9/23 câu có từ 2 gold page, ví dụ q18 cần quy tắc "chỉ ngừng ở bản major, báo trước ≥ 6 tháng" (`about-deprecation-process`) và "major ra khoảng mỗi năm" (`installing-upgrading`); (3) **mâu thuẫn** q11: `features-pdf-export` ghi "None. The PDF writer is built into Nexus", còn `about-security`, `third-party-libraries`, `installing-upgrading` nói PDF export dùng/cần PDFKit.

## 2. Chunking, BM25, flat RAG

`fixed` 499 chunk (≤ 1.200 ký tự), `heading` 808 chunk (trung vị 386). Chỉ BM25. Recall trang gold trung bình trên 23 câu:

| Biến thể | k=1 | k=3 | k=6 | Đủ mọi gold (k=6) |
|---|---|---|---|---|
| `fixed` | 64,5% | 88,4% | 92,0% | 19/23 |
| `heading` | 72,5% | 89,9% | 93,5% | 20/23 |
| `heading`, bỏ breadcrumb | 65,9% | 89,9% | 93,5% | 20/23 |
| `heading`, tokenizer không tách tên | 74,6% | 87,7% | 95,7% | 21/23 |

- **Theo câu (top-6):** chỉ khác ở q11 (`fixed` 2/3, `heading` 3/3); q01, q23 cả hai đủ; q09, q10, q18 cả hai 1/2. Nhưng ở q11 không chunk nào chứa câu "built into Nexus": đúng trang chưa chắc đúng đoạn.
- **Breadcrumb** đưa tên trang và heading vào chữ của chunk, nên đoạn không nhắc lại tên tính năng vẫn khớp câu hỏi; lợi ích chỉ thấy ở k=1 (72,5% so với 65,9%). **Tokenizer** tách `selfLinks` → `self, links`, `webGLSupport` → `web, gl, support` để từ thường khớp tên API, nhưng trên 23 câu **không có lợi ích nhất quán** (hơn ở k=3, kém ở k=1, k=6).

## 3. Agentic loop

| Câu | Bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 | 1 | `answer` | judge: đủ |
| câu ngoài bộ* | 2 | `follow_links(features-self-links)` → `answer` | judge: đủ |
| q24 | 4 | `search` ×3 → `follow_links(graph-nexus)` | hết bước, từ chối đúng |
| q25 | 2 | `search` → `search("Svelte")` | kẹt, từ chối đúng |

\* "Which pages should I read next after the Self Links page…?"; trong 25 câu chính chỉ q24 dùng `follow_links`.

**Chi phí mỗi câu:** flat 1 lời gọi, 1.583 / 232 token, 0,0055 USD; agentic **2,24 lời gọi**, 3.116 / 389 token, 0,0050 USD, chậm hơn 1,9 giây (q24: 5 lời gọi, 12.773 token vào). Agentic vẫn rẻ vì judge dùng model fast và lần tìm đầu chỉ lấy 4 chunk. Judge hiếm khi đòi tìm thêm: 21/25 câu dừng ở bước 1, kể cả khi thiếu trang gold (q09, q10, q11, q18); ở q11 hai nguồn tìm được đồng ý với nhau nên agent trả lời một phía.

## 4. Compiled wiki

110 trang → 22 bài; 16 trang `timeline-react` bị coi là bản trùng. 714/725 gạch đầu dòng "Key facts" có `[slug]`, không có slug bịa. Chi phí index: 132 lời gọi (110 fast + 22 strong), 305.699 / 139.503 token, **1,048 USD**.

- **Dòng CONFLICT** (bài `export`, nguyên văn): "CONFLICT: PDF export needs no dependency because the PDF writer is built into Nexus [graph-nexus-features-pdf-export] vs legacy UMD installations needing `pdfkit.standalone.cjs` and `svg-to-pdfkit.cjs` for PDF and SVG-to-PDF export [graph-nexus-installing-upgrading]."
- **Kiểm tra trang gốc:** đúng (`installing-upgrading` ghi hai file PDFKit "Required for PDF export" trong mục cài đặt cũ), nhưng bỏ sót bằng chứng mạnh hơn ở `about-security` ("requires importing PDFKit") vì trang này thuộc bài khác. Hỏi wiki q11 vẫn trả lời một phía vì retriever không lấy bài `export`: phát hiện lúc biên dịch không bảo đảm trả lời đúng lúc hỏi.

## 5. Knowledge graph

| Lớp | Node | Cạnh |
|---|---|---|
| deterministic | Symbol 266, Page 110, Section 11, Object 11 (**398**) | MENTIONS 434, LINKS_TO 347, MEMBER_OF 256, IN_SECTION 110, NEXT 95 (**1.242**) |
| llm | Feature 204, Option 143, Value 90, Method 69, Component 66, Library 53, Mode 37, Event 31 (**693**) | CONFIGURED_BY 250, REQUIRES 238, PART_OF 122, DEFAULT_IS 86, ALTERNATIVE_TO 74, IGNORES 44, INCOMPATIBLE_WITH 40, REPLACED_BY 26 (**880**) |
| derived | – | MENTIONED_IN 1.218, RELATED 658 (**1.876**) |

Tổng 1.091 node, 3.998 cạnh. Chi phí index: 110 lời gọi strong, 214.820 / 92.388 token, **1,354 USD**.

- **Tỉ lệ bị loại: sai ontology 0% (0/880), sai evidence 0% (0/880)**; 29 triple chỉ qua nhờ trùng ≥ 70% từ. 0% không có nghĩa là đúng hết: thử tay, bộ lọc vẫn cho qua một câu bịa dùng lại từ vựng của trang.
- **3 triple hữu ích:** `view3d -INCOMPATIBLE_WITH-> map mode` (q10); `centrality metrics -IGNORES-> self links` (q06); `PDF export -REQUIRES-> PDFKit` (q11).
- **Triple sai lọt lưới:** `expandedRowId -REPLACED_BY-> lens`, evidence "All APIs referencing open and closed groups have been removed." Câu trích có thật nhưng chỉ nói API bị **xoá**; bộ lọc kiểm câu trích có trên trang, **không kiểm nó có chứng minh quan hệ không**.

## 6. GraphRAG

**q11:** subgraph 223 node, 469 cạnh, chạm đủ 4 trang PDF (`pdf-export`, `about-security`, `third-party-libraries`, `installing-upgrading`); flat top-6 có `pdf-export` nhưng chỉ phần Introduction. `graph`, `hybrid` **nêu được mâu thuẫn**, flat trả lời "Yes": câu "built into Nexus" vào ngữ cảnh nhờ **evidence trên cạnh** `PDF writer -[PART_OF]-> Nexus`. Recall của graph ở q11 chỉ 2/3 vì `pages` chỉ tính trang có đoạn văn.

| Truy hồi | Gold recall | Node / cạnh TB | Token ngữ cảnh TB |
|---|---|---|---|
| flat top-6 | 93,5% | – | 953 |
| graph, có hub cut-off | 84,1% | 268 / 596 | 2.602 |
| graph, **bỏ** hub cut-off | 84,1% | 544 / 1.494 | 2.625 |
| hybrid | 97,8% | – | 2.774 |

Graph mất trang gold ở q11, q13, q14, q18, q23 vì trang kèm đoạn văn được xếp theo số fact trích dẫn (q14: hai trang gold là seed nhưng không fact nào trích). **Bỏ hub cut-off:** subgraph gấp khoảng 2 lần (q11: 379 node, 1.004 cạnh) nhưng recall và câu trả lời q06, q09, q10, q11 không đổi, vì giới hạn 40 fact và 6 trang phía sau đã lọc phần thêm.

## 7. Benchmark

175 lượt (6 hệ thống × 25 câu, cộng 25 lượt `global` ở mục 9), không lỗi. Giá USD / 1 triệu token: strong 2 / 10, fast 0,1 / 0,5.

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 10% | 0% | 4,89 | 1,0 | 80 / 470 | 0,0049 | 0 |
| flat | 90% | 93% | 2,27 | 1,0 | 1583 / 232 | 0,0055 | 0 |
| agentic | 94% | 92% | 4,19 | 2,2 | 3116 / 389 | 0,0050 | 0 |
| wiki | 88% | 96% | 2,57 | 1,0 | 3483 / 260 | 0,0096 | 0 |
| graph | 80% | 84% | 2,82 | 1,0 | 4494 / 280 | 0,0118 | 0 |
| hybrid | 90% | 98% | 3,07 | 1,0 | 4735 / 277 | 0,0122 | 0 |
| global | 52% | 94% | 28,68 | 23,0 | 25781 / 1671 | 0,0081 | 0 |

| loại (n) | closed_book | flat | agentic | wiki | graph | hybrid | global |
|---|---|---|---|---|---|---|---|
| aggregation (2) | 0% | 75% | 75% | 100% | 75% | 75% | 50% |
| conflict (1) | 0% | 50% | 50% | 50% | 100% | 100% | 50% |
| cross_component (3) | 0% | 100% | 100% | 67% | 67% | 100% | 17% |
| multi_hop (4) | 12% | 88% | 88% | 100% | 75% | 75% | 38% |
| single_hop (13) | 4% | 92% | 100% | 88% | 81% | 92% | 58% |
| unanswerable (2) | 75% | 100% | 100% | 100% | 100% | 100% | 100% |

**1. Theo loại câu** (nhóm nhỏ: một câu đổi 12,5–100 điểm %): **conflict** `graph`, `hybrid` thắng (q11 nêu cả hai phía). **multi_hop, aggregation** `wiki` dẫn (q18 đủ điểm, flat 0,5 vì thiếu "major mỗi năm"; q07 nêu đủ betweenness tính hướng). **single_hop** `agentic` 100%. **cross_component** graph mất q14 (loại hai trang gold rồi trả lời "không đề cập"). Đúng dự đoán ở mục 0 với conflict; ở aggregation, multi_hop flat kém wiki nhưng vẫn 75–88%. **Nhóm bonus** multi_hop + cross_component + conflict (n=8): flat, agentic, hybrid 87,5%, graph 75%, **không đạt** điều kiện hơn flat 15 điểm; với flat đã 7/8, graph đúng cả 8 câu cũng chỉ hơn 12,5 điểm.

**2. Recall giải thích accuracy kém.** Điểm TB khi recall 100% / dưới 100%: flat 0,90 / 0,83; graph 0,83 / 0,60 (nhóm dưới chỉ 1–5 câu). **Recall cao vẫn sai:** q03, q17 của graph, hybrid có recall 100% nhưng ngữ cảnh thiếu câu then chốt ("Organic is a force-directed", "currently in beta"); q11 của flat cũng vậy. Ngược lại flat đúng q09, q10 với recall 50%.

**3. Hoà vốn: không bao giờ.** Số câu = chi phí index / (chi phí mỗi câu của flat − của hệ thống); mẫu số âm vì mỗi câu của wiki (0,0096), graph (0,0118), hybrid (0,0122) đắt hơn flat 1,74–2,23 lần. Sau 1.000 câu: flat ≈ 5,49 USD; wiki ≈ 1,05 + 9,56 = 10,61; graph ≈ 1,35 + 11,79 = 13,14.

**4. Judge.** **Kiểm tra 5 câu: đồng ý 5/5** (q09 wiki 0; q12 wiki 0,5; q21 hybrid 1; q19 graph 0,5; q23 flat 1), đối chiếu trang gốc; 5 câu chọn phân tầng theo điểm và không gồm các câu bàn dưới đây, nên có thể cao hơn thực tế. **Lỗi judge** (judge không thấy tài liệu): q22 ba hệ thống cùng viết "object containing the id of its parent" (đúng trang gốc) nhưng hybrid được 1, flat và graph 0,5; q16 graph, hybrid bị trừ vì ý "gắn handler bằng `chart.on` trước khi nạp dữ liệu" có thật; q13 flat bị trừ vì ý "`focus` trên groups bị xoá" có thật. Bỏ 5 lần trừ sai này thì flat 90→**94%**, bằng agentic. **Thiên lệch:** judge cùng model với generator có thể ưu tiên câu của chính nó (Panickssery et al., 2024), nhưng mọi hệ thống dùng chung generator nên dễ nâng điểm tuyệt đối hơn là đổi thứ hạng; không thấy ưu tiên câu dài (Zheng et al., 2023): câu bị trừ còn dài hơn (flat 83 so với 57 từ).

**5. Khoảng tin cậy 95%** (bootstrap 1.000 lần, điểm %): agentic − flat +4 [0; +10]; hybrid − flat 0 [−10; +10]; wiki − flat −2 [−16; +12]; graph − flat −10 [−22; 0]; flat − closed_book +80 [+68; +92]. **Chưa có bằng chứng hệ thống RAG nào hơn flat.** Giới hạn: 25 câu, một lần chạy, conflict chỉ 1 câu, không đặt được temperature, judge cùng model; giá theo `.env`, chưa đối chiếu hoá đơn.

## 8. Khuyến nghị

Với tài liệu SDK thật của công ty, tôi chọn **flat RAG (chunk theo heading + BM25)** làm mặc định: 90% (94% sau phép thử độ nhạy), 0,0055 USD và 2,27 giây mỗi câu, không cần index bằng LLM, và không hệ thống nào hơn nó có ý nghĩa thống kê; `agentic` hơn +4 điểm nhưng khoảng tin cậy chạm 0 và chậm gấp 1,8 lần. Rủi ro lớn nhất của flat là trả lời một phía khi tài liệu mâu thuẫn (q11); nếu điều này quan trọng, tôi sẽ thử `hybrid` cho riêng loại câu đó, chấp nhận 1,354 USD index và chi phí mỗi câu gấp 2,2 lần, sau khi có thêm câu `conflict` và một judge được xem tài liệu nguồn.

## 9. Bonus: global summaries

**Cách làm** (`kb/global_rag.py`, theo Global search của Microsoft GraphRAG): Louvain (`seed=0`) trên cạnh LLM và `MENTIONED_IN` ra 23 cộng đồng; 22 cộng đồng có ≥ 3 fact được model strong viết báo cáo có `[slug]`. Lúc hỏi, **map**: model fast chấm 0–100 cả 22 báo cáo và rút ý; **reduce**: 20 ý tốt nhất vào `generate()`. Index thêm 22 lời gọi, **0,341 USD**.

**Kết quả:** aggregation q07 **1** (đủ betweenness, PageRank tính hướng, eigencentrality bỏ qua), q21 **0**, cả nhóm 50% (flat 75%, wiki 100%); trên 25 câu chỉ 52%, kém flat −38 điểm [−56; −20], 28,7 giây mỗi câu. **Nguyên nhân:** báo cáo viết chỉ từ triple, nên chi tiết không thành triple thì mất (danh sách ngôn ngữ q21, mốc Leaflet 1.3.4 q08); hệ thống từ chối 8/23 câu có đáp án, 7 câu có recall 100%. Global summaries hợp câu gom danh sách như q07, nhưng với corpus SDK chủ yếu tra chi tiết thì không đáng chi phí.
