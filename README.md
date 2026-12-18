# OV Process Studio

CSV ve XLSX olay kayıtlarını incelemek için Türkçe Streamlit uygulaması.
Dosya yüklemeden 120 sentetik mühendislik değişiklik talebiyle açılır.

## Kurulum

Python 3.11 ve sistemde Graphviz gerekir. Windows'ta Graphviz bin klasörünü PATH'e
ekleyin. macOS için `brew install graphviz`, Debian/Ubuntu için `sudo apt install graphviz` kullanabilirsiniz.

```bash
git clone --branch feature/process-mining-studio https://github.com/varhanoguz/mini-process-miner-OV.git
cd mini-process-miner-OV
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux için yukarıdaki satır yerine
# source .venv/bin/activate
dot -V
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Veri hazırlama

Her satır bir olaydır. Aynı sürece ait satırlarda aynı vaka kimliğini kullanın.
Sütun adlarını arayüzden eşleştirin. XLSX'te çalışma sayfasını seçin.
CSV için UTF-8 veya Windows-1254 ve virgül, noktalı virgül, sekme veya | desteklenir.
Baştaki sıfırları korumak için Excel'deki kimlikleri metin olarak saklayın.

```csv
case_id,activity,timestamp,Birim
CR-01,Talep,2026-01-05 08:00,Yapı
CR-01,İnceleme,2026-01-05 10:00,Yapı
CR-01,Onay,2026-01-06 11:00,Yapı
```

Zamanlar UTC'ye çevrilir. Saat dilimi belirtilmemişse UTC varsayılır.
Eşit zamanlarda dosya sırası korunur. Geçersiz olayların sayısı gösterilir.
Veri Streamlit sunucusunda işlenir. Hassas kayıtlar için yerel kurulum kullanın.

## Analiz

- **DFG** doğrudan ardışık aktiviteleri sayar. **Frequency** olay ve geçiş hacmini, **Performance** ardışık zaman farklarının ortalama, medyan veya maksimumunu gösterir. Bu süre beklemeyi de içerebilir.
- **Petri Net**, **BPMN** ve **Process Tree** aynı filtreli olaylardan PM4Py Inductive Miner ile keşfedilir. Model gözlemlenmemiş yolları da kapsayabilir.
- Önce tam vakalar dışlanır. Sonra olay, tarih ve ek alan filtreleri, minimum aktivite sıklığı ve varyant seçimi uygulanır. A → B → C dizisinde B olayını çıkarmak A → C üretir. Minimum geçiş eşiği yalnızca haritayı etkiler.
- Gruplar sekmesinde aktivite, vaka veya herhangi bir ek sütun seçilebilir. Grup medyanı, her vakanın o grupta görülen son ve ilk zamanı arasındaki farkların medyanıdır. Tek olayın süresi sıfırdır.
- Haritayı sürükleyin, +/− ile yakınlaştırın veya SVG indirin. Filtrelenmiş olayları ve geçiş tablosunu CSV olarak alabilirsiniz. Formül benzeri metinlere dışa aktarmada tek tırnak eklenir.
- Büyük haritalarda önce aktiviteleri ve varyantları daraltın. Vaka kimliği olarak her satırda farklı değer taşıyan bir alan seçerseniz geçiş oluşmaz.

Testleri çalıştırmak için `python -m unittest -v` kullanın.

Orijinal Mini Process Miner çalışması Dennis Arrindell'e aittir.
[PM4Py](https://pm4py.fit.fraunhofer.de/), pandas, Streamlit ve Graphviz kullanır.
