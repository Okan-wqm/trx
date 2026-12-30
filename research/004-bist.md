# Borsa İstanbul taraması (28 Aralık 2026 kapanışı)

Bu bir araştırma listesidir, geçmişe dönük test edilmiş bir strateji değildir: batan ve borsadan çıkan Türk şirketlerini içeren ücretsiz bir veri bulunamadı.

## Kurallar
Fiyat verisi temiz; değer ≥ 500 mn $; faaliyet marjı ≥ %5 ve son çeyrek kârlı; serbest nakit pozitif; net borç ≤ 3 x faaliyet kârı; 2 yıllık reel ciro büyümesi ≥ %5 ve son çeyrek reel büyüme; dolar bazında 3 yıllık zirveden ≥ %30 düşüş; nakit getirisi ≥ %6.

## Sonuç
196 şirketin 148'inde veri tamdı. Bütün kuralları geçen 2 şirket: RGYAS, TABGD.
`secilen.csv` bunlara, tek kuralı kaçıran iki şirketi yargıyla ekler: MPARK (düşüş %28), THYAO (borç/faaliyet kârı yüksek).

## İlk çalıştırmadan sonra düzeltilen ölçüm hataları
Eşikler değişmedi, yalnızca yanlış ölçülen veri düzeltildi:
- Yahoo geçmiş yılı zaten enflasyona göre düzeltilmiş veriyor; enflasyon iki kez düşülüyordu. BİM'in 2024 kârıyla doğrulandı (18,587 x 1,3089 = 24,33 milyar TL).
- Borusan Boru ve Çelebi'nin geçmiş yılları düzeltilmiş değil. Dolar bazında 2 yıllık büyümeleri yaklaşık sıfır; bu düzeltmeyle listeden çıktılar.
- Tüpraş'ın hisse sayısı Yahoo'da 100 kat hatalı.

## Sınırlar
- Bankalar, sigortalar ve bazı holdingler faaliyet kârı bildirmediği için dışarıda. Ereğli, Turkcell, TAV, Mavi gibi 48 şirkette veri eksik.
- Serbest nakit, faiz ve kira ödemelerinden önce olabilir. Borçlu (RGYAS) ve çok kira ödeyen (TABGD, MPARK) şirketlerde gerçek nakit getirisi daha düşüktür.
- Döviz bazlı defter tutan başka şirketler olabilir; listeye giren her şirkette kontrol et.
