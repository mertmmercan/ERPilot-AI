# 🧭 ERPilot AI — Stok Yönetiminde Yapay Zekâ Yardımcı Pilotunuz

> Küçük ve orta ölçekli işletmeler için **yerel yapay zekâ destekli** stok yönetimi.
> Veriler PostgreSQL'de, AI asistanı Ollama + Qwen 2.5 ile **tamamen bilgisayarınızda** çalışır; hiçbir stok verisi internete gönderilmez.
>
> *Ekran görüntüleri kurgusal demo verisiyle alınmıştır.*

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Qwen%202.5-000000)
[![tests](https://github.com/mertmmercan/ERPilot-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/mertmmercan/ERPilot-AI/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/license-MIT-blue)

**EN:** ERPilot AI is a local-first inventory management app (Streamlit + PostgreSQL) with an on-device AI assistant (Ollama + Qwen 2.5). All numbers are computed deterministically in Python; the LLM only explains them, so it can never invent purchase quantities.

![Dashboard](docs/screenshots/dashboard.png)

## Neden?

Küçük işletmelerde stok takibi çoğunlukla Excel'de yürür: miktarlar güncel kalmaz, kritik seviyeler geç fark edilir, siparişler fazla ya da eksik verilir. ERPilot AI tek bir problemi — **stok yönetimini** — iyi çözmeye odaklanır.

## Özellikler

| Modül | Neler yapılabilir |
|---|---|
| **Dashboard** | KPI kartları (ürün sayısı, kritik stok, stok değeri, hareket sayısı), 30 günlük giriş/çıkış grafiği, kategori dağılımı, en çok çıkan ürünler, kritik stok listesi |
| **Ürün Yönetimi** | Ürün ekleme/düzenleme, kategori yönetimi, arama ve filtreleme, renkli durum rozetleri (Normal · Kritik · Tükendi · Pasif) |
| **Stok Hareketleri** | Stok giriş/çıkış, kritik seviyeye düşünce anında uyarı, filtrelenebilir işlem geçmişi |
| **AI Asistanı** | Doğal dilde soru-cevap, hazır soru önerileri, satın alma önerileri + AI yorumu, kritik stok analizi ("stok kaç gün yeter?") |

<table>
<tr>
<td><img src="docs/screenshots/assistant_chat.png" alt="AI Asistanı"></td>
<td><img src="docs/screenshots/purchase.png" alt="Satın alma önerileri"></td>
</tr>
<tr>
<td><img src="docs/screenshots/products.png" alt="Ürün yönetimi"></td>
<td><img src="docs/screenshots/stock.png" alt="Stok hareketleri"></td>
</tr>
</table>

## AI nasıl çalışıyor?

LLM'e **SQL yazdırılmaz** ve **hesap yaptırılmaz**:

```mermaid
flowchart LR
    Q[Kullanıcı sorusu] --> C[Soru sınıflandırma]
    C --> F[Güvenli Python fonksiyonları]
    F --> DB[(PostgreSQL)]
    DB --> D[Hesaplanmış veri + toplamlar]
    D --> L[Ollama / Qwen 2.5]
    L --> A[Türkçe yanıt]
```

1. Soru anahtar kelimelerle sınıflandırılır (kritik stok, satın alma, en çok çıkan, stok değeri, kategori, ürün adı).
2. İlgili veriler önceden yazılmış Python fonksiyonlarıyla çekilir; **tüm sayılar ve toplamlar Python'da hesaplanır**.
3. Model yalnızca bu veriyi yorumlar. Her yanıtın altında "Yanıtın dayandığı sistem verisi" gösterilir, kullanıcı doğrulayabilir.
4. Ollama kapalıysa uygulama çalışmaya devam eder; asistan ham veriyi gösterir.

**Satın alma önerisi:** `Önerilen miktar = Minimum stok − Mevcut stok` (yalnızca minimumun altındaki ürünler için).

## İş kuralları

- Stok miktarı yalnızca **stok hareketleriyle** değişir; her giriş/çıkış `stock_movements` tablosuna kaydedilir (denetlenebilirlik).
- Stok güncellemesi ve hareket kaydı **tek bir transaction** içindedir; satır `SELECT … FOR UPDATE` ile kilitlenir.
- Stok negatif olamaz (uygulama + veritabanı `CHECK` kısıtı), miktar pozitif tam sayı olmalıdır, çıkış mevcut stoğu aşamaz.
- SKU benzersizdir (büyük/küçük harf ve boşluk normalize edilir).
- Hareketi olan ürün silinmez, **pasife alınır**; geçmiş korunur.
- Açılış stoğu da "Açılış stoğu" açıklamalı bir giriş hareketi olarak kaydedilir.

## Kurulum

**Gereksinimler:** Python 3.11+, PostgreSQL 13+, [Ollama](https://ollama.com) (AI için, isteğe bağlı)

```bash
git clone https://github.com/mertmmercan/ERPilot-AI.git
cd ERPilot-AI

python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # Windows: copy .env.example .env
# .env içindeki DATABASE_URL'de PostgreSQL şifrenizi yazın

ollama pull qwen2.5:7b        # daha hafif model için: qwen2.5:3b (.env'de OLLAMA_MODEL)

python scripts/seed_data.py   # isteğe bağlı: 18 ürün, ~500 hareketlik demo verisi
streamlit run app.py
```

Uygulama `http://localhost:8501` adresinde açılır. `erpilot` veritabanı ve tablolar ilk çalıştırmada otomatik oluşturulur.

### Kendi verinizle kullanım

- Demo verisi **isteğe bağlıdır**. `seed_data.py` çalıştırmazsanız uygulama boş başlar; kategorilerinizi ve ürünlerinizi **Ürün Yönetimi** sayfasından ekleyin.
- Demoyu denedikten sonra temiz bir başlangıç için veritabanını silin (`DROP DATABASE erpilot;`) — uygulama bir sonraki açılışta boş olarak yeniden oluşturur.
- Mevcut stoklarınızı aktarırken ürünü eklerken **Açılış stoğu** alanını kullanın; bu miktar geçmişe "Açılış stoğu" hareketi olarak yazılır.
- Tüm ayarlar `.env` dosyasındadır: farklı veritabanı adı, uzak bir PostgreSQL sunucusu veya farklı bir Ollama modeli (`qwen2.5:3b`, `llama3.1` vb.) kullanabilirsiniz.
- `.env` dosyası `.gitignore` içindedir; şifreniz depoya gönderilmez.

### Sorun giderme

| Belirti | Çözüm |
|---|---|
| "PostgreSQL bağlantısı kurulamadı" | PostgreSQL servisinin çalıştığını ve `.env` içindeki kullanıcı/şifrenin doğru olduğunu kontrol edin. |
| Kenar çubuğunda "AI çevrimdışı" | `ollama serve` ile Ollama'yı başlatın. Stok işlemleri AI olmadan da çalışır. |
| "Model yok" uyarısı | `ollama pull qwen2.5:7b` (veya `.env`'deki `OLLAMA_MODEL`). |
| AI yanıtları yavaş | Daha hafif model kullanın: `.env` → `OLLAMA_MODEL=qwen2.5:3b`. |
| Kod değişikliği görünmüyor | Streamlit'i `Ctrl+C` ile durdurup yeniden başlatın. |

## Testler

```bash
python -m pytest -q
```

Testler bellek içi SQLite kullanır, PostgreSQL gerektirmez ve her push'ta GitHub Actions'ta çalışır. İş analizi dokümanındaki senaryoların yanı sıra satın alma formülü, pasife alma ve AI soru eşleştirme (yazım hatası toleransı dahil) testleri de vardır:

| ID | Senaryo | Beklenen |
|---|---|---|
| TC-01 | Yeni ürün ekleme | Ürün kaydedilir |
| TC-02 | Aynı SKU ile ürün ekleme | Hata gösterilir |
| TC-03 | Stok girişi | Stok artar |
| TC-04 | Yetersiz stoktan çıkış | İşlem engellenir, hareket oluşmaz |
| TC-05 | Minimum stok altına düşme | Kritik uyarı oluşur |
| TC-06 | AI stok sorgusu | Yanıt veritabanı verisine dayanır |
| TC-07 | Ollama kapalıyken | Stok modülleri çalışır |
| TC-08 | Negatif / sıfır / ondalık miktar | İşlem reddedilir |

## Proje yapısı

```
ERPilot-AI/
├── app.py                  # Giriş noktası, navigasyon, DB başlatma
├── config.py               # .env ayarları
├── database/
│   ├── connection.py       # Engine, session, otomatik DB oluşturma
│   └── models.py           # categories, products, stock_movements
├── services/               # İş kuralları (UI'dan bağımsız, test edilebilir)
│   ├── product_service.py
│   ├── stock_service.py
│   └── analytics_service.py
├── ai/
│   ├── ollama_client.py    # Yerel Ollama istemcisi
│   ├── prompts.py          # Sistem prompt'u ve hazır sorular
│   └── assistant.py        # Sınıflandırma + veri bağlamı
├── views/                  # Streamlit sayfaları
├── ui/components.py        # Tema, KPI kartları, rozetler, grafik stili
├── scripts/seed_data.py    # Demo verisi
└── tests/
```

## Veritabanı

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ STOCK_MOVEMENTS : has
    CATEGORIES {
        int id PK
        string name UK
    }
    PRODUCTS {
        int id PK
        string name
        string sku UK
        int category_id FK
        int quantity
        int min_stock
        decimal unit_price
        bool is_active
        datetime created_at
    }
    STOCK_MOVEMENTS {
        int id PK
        int product_id FK
        string movement_type
        int quantity
        string description
        datetime created_at
    }
```

## Kapsam dışı (ilk sürüm)

Muhasebe/faturalandırma, İK, müşteri ve satış yönetimi, çoklu depo, tedarikçi entegrasyonu, mobil uygulama, çoklu şirket.

## Yol haritası

- [ ] Excel/CSV dışa aktarma
- [ ] Docker Compose ile tek komut kurulum
- [ ] Tedarikçi bilgisi ve satın alma siparişi oluşturma
- [ ] Tüketim hızına göre dinamik minimum stok önerisi

## Lisans

[MIT](LICENSE)
