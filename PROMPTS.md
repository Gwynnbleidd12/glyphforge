# glyphforge — Claude Code Prompt Paketi (v2, canlı ve etkileşimli)

Sırayla git. Her aşamada:
1. Claude Code'u **plan modunda** aç (Shift+Tab ile geçilir) ve prompt'u yapıştır. Planı oku, uygunsa onayla.
2. Bitince **"Senin kontrolün"** listesini elle dene. Hissi Claude Code test edemez, onu sen test edeceksin.
3. Beğenmediğin şeyi yaz, düzelttir. Sahnenin başındaki sabitlerle kendin de oynayabilirsin, kaydedince pencere güncellenir.
4. Tamamsa şunu yaz: `Onaylıyorum. Commit at ve sürüm tag'ini koy.`
5. Yeni aşamaya `/clear` ile temiz oturumda başla.

---

## 0. Hazırlık

1. Python 3.11 veya üstü kurulu olsun: `python --version`
2. `glyphforge/` klasörü aç. `CLAUDE.md` köke, `DESIGN.md` ise `docs/` içine gelsin.
3. Klasörde `git init` çalıştır. GitHub'da `glyphforge` adında boş bir repo açıp remote olarak ekle.
4. Klasörde Claude Code'u aç, Prompt 1'i yapıştır.

ffmpeg'e Aşama 5'e kadar ihtiyacın yok. O zaman: `winget install Gyan.FFmpeg`

---

## Prompt 1 — Canlı çekirdek (v0.1)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını baştan sona oku. Projeyi bu tasarıma göre kuruyoruz. Bu aşama: Live core (v0.1).

Hedef: Fareyle dokunabildiğim, 60 fps çalışan bir glyph penceresi.

Yapılacaklar:
1. Proje iskeleti: pyproject.toml (src layout, `glyphforge` komutu, DESIGN §20'deki extras), MIT LICENSE, .gitignore, README taslağı, docs/CHANGELOG.md.
2. assets/fonts/: JetBrains Mono Regular ve OFL lisansı. İndiremezsen bana söyle, geçici olarak Consolas kullan.
3. core/: Frame, Shading, InputState, UpdateContext, RenderContext, Grid (DESIGN §4 ve §5).
4. glyphs/ ve color/: GlyphAtlas (density ölçümüyle), Ramp, LumaMapper (hysteresis dahil), Palette ve preset'ler.
5. fields/: length, smoothstep, mix, bump ve seeded fbm. Gerisi sonraki aşamada.
6. react/: şimdilik Spring, Spring2 ve CellBuffer (splat, decay). Yaylar kararlı bir yöntemle çözülsün.
7. gpu/: GlyphRenderer (DESIGN §10). Post FX henüz yok.
8. runtime/simulation.py: pencereden bağımsız, sabit 60 Hz adım mantığı. Tick'ler arası basışlar kuyruğa girsin, bir kez teslim edilsin.
9. runtime/live.py: pencere, LiveInput, resize, DPI, DESIGN §11'deki F tuşları (F9 hariç), debug overlay.
10. runtime/reload.py: hot reload. Hatalı kodda pencere kapanmasın, eski sahne çalışmaya devam etsin.
11. input/gestures.py: şimdilik yalnız velocity, speed ve pokes.
12. cli: `play` ve `still`. `still` headless context kullansın ve scripted input kabul etsin (basit bir JSON), böylece etkileşimi sen de resimle kontrol edebilirsin.
13. scenes/membrane.py: DESIGN §6'daki örnekten yola çık. İmlece doğru ağırlıkla uzanan, dokununca çınlayan ve iz kalan bir zar.
14. Testler: DESIGN §16'daki unit testlerden bu aşamaya ait olanlar ve frame-rate independence testi.

Kabul kriterleri:
- `glyphforge play scenes/membrane.py` 1600x900 pencere açıyor.
- Çember pencere boyutu ne olursa olsun yuvarlak, glyph'ler keskin.
- pytest ve ruff temiz.
- Overlay'deki aşama sürelerini DESIGN §15 bütçesiyle karşılaştır. Pencereyi sen açamıyorsan bunu söyle, hangi sayılara bakacağımı yaz.

Kapsam dışı: FX, ses, kayıt, layout.
Tag'i ben onayladıktan sonra koy. Türkçe özet yaz.
```

**Senin kontrolün:** F2'ye bas, fps 60 civarında mı? Hızlı hızlı tıkla, kaçan tıklama var mı? Pencereyi büyüt. Sahne dosyasında bir sayı değiştirip kaydet. Sonra bilerek bir syntax hatası yaz: pencere ayakta kalmalı. **Fps 60'ın çok altındaysa diğer aşamaya geçme, overlay'deki sayıları sohbete getir.**

---

## Prompt 2 — Etkileşim araçları (v0.2)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Interaction toolkit (v0.2). DESIGN §7 bu aşamanın şartnamesi.

Yapılacaklar:
1. input/gestures.py: §7.1 tablosunun tamamı. Eşikler tek bir GestureConfig içinde olsun.
2. react/: Envelope, Cooldown, After, Drive, StateMachine, Ripples, Particles; CellBuffer'a line, diffuse ve advect ekle.
3. fields/: SDF'ler (circle, ellipse, box, segment, smooth_union), polar yardımcılar, gradient noise.
4. EdgeMapper.
5. fx/: §9'daki cell FX ve GLSL post FX zinciri. Parametreler sahne state'inden her kare değişebilsin. --reduced-flashing çalışsın.
6. input/script.py: jestleri kodla tarif eden ScriptInput (move, poke, hold, drag, shake, wait). Hem testlerde hem `still` için kullanılsın.
7. scenes/playground.py: 1-6 tuşlarıyla geçilen altı küçük oda:
   1 dalgalanan sıvı, 2 imleçten kaçan parçacık sürüsü, 3 çekip bırakılan yaylı ip, 4 kazınan ve iyileşen yüzey, 5 ısı bırakan iz, 6 sallayınca dağılıp kendini toplayan bir yazı.
   Her oda tek bir aracı gösteren kısa ve okunabilir kod olsun.
8. Testler: her jest için ScriptInput ile pozitif ve negatif örnek (ör. yavaş hareket shake sayılmaz), StateMachine geçişleri, Ripples'ın uzun sürede patlamaması, FX'in shape ve dtype'ı koruması.

Kabul kriterleri: altı oda da çalışıyor, her oda için aşama süreleri ölçüldü, pytest ve ruff temiz.
Tag'i ben onayladıktan sonra koy. Türkçe özet yaz; her araç için "ne zaman kullanırım" cümlesi olsun.
```

**Senin kontrolün:** Altı odada beşer dakika oyna. Yavaş ve sert hareket gerçekten farklı mı hissettiriyor? En çok hangisi hoşuna gitti? Onu not et, sıradaki sahnelere fikir olur.

---

## Prompt 3 — Vigil: seninle yaşayan göz (v0.3)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Vigil (v0.3), motorun vitrin sahnesi.

Karanlıkta asılı bir göz. Bir animasyon değil, bir canlı: bakar, irkilir, sinirlenir, uyur, hatırlar. Tasarım özgün olsun, var olan bir eserin kopyası olmasın. Önce DESIGN §7.3'teki altı kuralı oku; bu sahne o kurallara göre değerlendirilecek.

Beden:
- Göz küresi, iris lifleri, pupil, alt ve üst kapak, damarlar, çevresinde karanlık deri. Hepsi procedural.
- Bakış: imleci pürüzsüz değil, gerçek göz gibi küçük sıçramalarla (saccade) ve hafif gecikmeyle izler. Sabitken mikro titreme.
- Nefes, düzensiz kırpma ve kalp atışı hep var. Kalp hızı duruma bağlı.

İç durum (Drive): pain, anger, trust, fatigue, curiosity.
Ruh hali (StateMachine): asleep, calm, curious, wary, hurt, furious, dizzy, consuming.

Etkileşimler:
- Yaklaşma: hızlı gelirsen kısılır, yavaş gelirsen merakla açılır ve pupil büyür.
- Dürtme: sertliğe göre irkilme. Yeri iz bırakır, damarlar oradan yayılır. Tekrarladıkça tepki değişir: şaşkınlık → acı → öfke.
- Basılı tutma: kapağı zorla açık tutar. Uzun sürerse göz kanlanır ve yaş akar.
- Sürükleme: üst kapak tutulup aşağı çekilebilir, direnç hissedilir, bırakınca geri fırlar.
- Yavaş okşama (kapak üstünde, basmadan): sakinleşir, trust artar, gözü ağırlaşır.
- Sallama: başı döner, iris merkezden kaçar.
- Hareketsiz kalma: bakışma yarışı. İmleci oynatmadan beklersen o da kırpmaz; önce kim bozarsa kaybeder, tepkisi farklıdır.
- Uzun süre girdi yok: sıkılır, etrafa bakar, uyur. Ani hareketle sıçrayarak uyanır.
- Öfke dolunca (consuming): sahnenin çizdiği imleç pupile doğru çekilir, karşı koyarsan yavaşlar, yutulursa ekran kararır. Sonra göz başka bir ruh haliyle açılır. Gerçek sistem imlecine dokunma, DESIGN §11.

Hafıza: save_state/load_state ile trust, toplam dürtme sayısı ve kalıcı izler oturumlar arasında saklansın. Kötü davranan biri geri döndüğünde temkinli karşılansın. F5 hafızayı korur; hafızayı silmek için ayrı bir CLI seçeneği ekle (--forget). Kayıt dosyası repo dışında, kullanıcı veri klasöründe olsun.

Teknik:
- Sahne büyükse scenes/vigil/ paketi yap: body.py (çizim), mind.py (durum ve ruh hali), scene.py. mind.py grafik olmadan test edilebilsin. Hot reload pakette de çalışsın.
- Etkileşimler `ctx.emit` ile olay yayınlasın (flinch, blink, beat, swallow…). Sonraki aşama sesi bunlara bağlayacak.
- Overlay'de tüm drive'lar ve ruh hali görünsün.
- Testler mind.py için: 10 sert dürtme → furious; okşama → trust artar; 60 saniye sessizlik → asleep; hiçbir ruh halinde sonsuza kadar takılmaz.

Aşama aşama ilerle: önce beden (still göster, onayımı bekle), sonra bakış ve dürtme, sonra ruh hali, en son hafıza.
Tag'i ben onayladıktan sonra koy. Türkçe özet yaz ve ruh hali geçişlerini tablo olarak ver.
```

**Senin kontrolün:** Sahneyi bir arkadaşına hiçbir şey anlatmadan ver ve izle. Kaç tepkiyi kendi buldu? Nerede sıkıldı? En değerli geri bildirim bu. Ekran görüntüsünü ve izlenimini sohbete getir, birlikte rötuşlayalım.

---

## Prompt 4 — Ses (v0.4)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Audio (v0.4), DESIGN §13.

Yapılacaklar:
1. audio/synth.py: osilatörler, noise, ADSR, filtreler, delay, saturation. Sesler olabildiğince önceden buffer'a render edilsin.
2. audio/mixer.py: sounddevice callback'li canlı mixer. Callback içinde bellek ayırma ve kilit bekleme en azda olsun. Voice limiti ve master limiter ekle; ses hiçbir durumda aniden patlamasın.
3. Olay → ses eşlemesi: strength ses seviyesini ve tonu, pozisyon pan'i değiştirsin. Aynı ses üst üste gelince küçük varyasyonlar olsun.
4. Sürekli sesler: state'e bağlı parametreler (drone, nefes).
5. Aynı olay listesinden offline WAV üreten yol (Aşama 5 kullanacak).
6. Vigil ses tasarımı: karanlık drone, ruh haline göre hızlanan kalp, ıslak kırpma, dürtmede kısa ve organik bir ses, öfkede distortion'lı alt frekans, yutulunca tam sessizlik.
7. F10 mute, --no-audio, --volume. Ses cihazı yoksa sessiz çalışsın.
8. Testler: aynı olaylar → aynı WAV, olay zamanlaması, limiter tepe değeri.

Ses açıkken kare süresinin değişmediğini ölç. Tag'i ben onayladıktan sonra koy. Türkçe özet yaz.
```

**Senin kontrolün:** Önce sesi kısık aç, sonra kulaklıkla dinle. Tıklama ile ses arasında gecikme duyuyor musun? Cızırtı var mı?

---

## Prompt 5 — Kayıt, video ve kod paneli (v0.5)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Record + export (v0.5), DESIGN §12 ve §14.

Hedef: Canlı oynuyorum, F9 ile kaydediyorum, sonra aynı oturumu kaliteli video olarak alıyorum.

Yapılacaklar:
1. record/recording.py: .gfrec formatı, F9 ile başlat/durdur. Kayıt oturum ortasında başlarsa state doğru aktarılmalı: sahneyi kayıt için kayıtlı bir başlangıç state'iyle yeniden başlat ve bunu ekranda belirt.
2. input/replay.py ve `replay` komutu.
3. runtime/offline.py ve `export`: headless FBO → ffmpeg pipe (libx264, yuv420p, crf 18), ses mux dahil. --fps 30|60, --scale, --size, --quality high. En-boy oranı kayıttan farklıysa anlaşılır hata ver.
4. Export'ta imleç görünsün: sahne kendi imlecini çizmiyorsa motor bir imleç çizsin, tıklamada küçük bir geri bildirim olsun.
5. ui/: Layout, TextLayer, Hud, CodePanel. Kod paneli canlıda da çalışsın: olay tetiklenince `# @mark` ile eşleşen kod bloğu yansın ve panel oraya yumuşakça kaysın. Bloklar çok hızlı değişiyorsa okunabilir kalması için minimum gösterim süresi olsun.
6. `play --layout code --handle @gwynbleiddev`; Shorts için üstte sahne, altta kod. `--size shorts` DESIGN §18'deki gibi tam çözünürlükte çizip pencerede küçültülmüş göstersin; imleç koordinatları buna göre doğru kalsın.
7. Vigil koduna işaretleri ekle.
8. Testler: record → replay aynı state ve aynı Frame'ler; layout'ta imleç koordinatı; bozuk veya eski sürüm kayıtta anlaşılır hata.

Kabul kriterleri: en az 20 saniyelik bir kayıttan 1080x1920 sesli MP4 çıkıyor. Export süresini ölç ve yaz.
Tag'i ben onayladıktan sonra koy. Türkçe özet yaz.
```

**Senin kontrolün:** `glyphforge play scenes/vigil/scene.py --size shorts --layout code` ile oyna, kaydet, export al. Video, oynadığın anla birebir aynı mı? İlk Short'un bu. Yayınlamadan önce sohbete getir, hook'u birlikte seçelim.

---

## Prompt 6 — Duyular: resim, mikrofon, kamera (v0.6)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Senses (v0.6).

Yapılacaklar:
1. sources/: resim, video ve webcam'i hücre ızgarasına indirip Shading üreten kaynaklar (fit/fill, contrast, gamma, palette veya orijinal renk). Bunun için DESIGN §17'ye sources/ klasörünü ekle.
2. input/sensors.py: ayrı thread'de çalışan mikrofon (level, onset) ve webcam yüz konumu (face_x, face_y, face_size, face_present). Sonuçlar InputState.signals'a gelsin. Ana döngü hiçbir zaman bunları beklemesin. Yüz tespiti için kurulumu basit, yerelde çalışan bir yöntem seç ve gerekçesini yaz.
3. Gizlilik: ikisi de varsayılan olarak kapalı, yalnız --mic ve --camera ile açılır. Açıkken ekranda gösterge olsun. Görüntü ve ses diske yazılmaz, hiçbir yere gönderilmez; kayıtta yalnız türetilmiş sayılar bulunur.
4. scenes/mirror.py: kendimi canlı glyph olarak gördüğüm ayna. Fareyle yüzeyi bozabileyim, hareket ettikçe iz kalsın, yüksek seste glitch olsun.
5. scenes/relic.py: verdiğim bir resmi (`--image`) glyph'lere çevirip fareyle parçalayabildiğim, sonra kendini toplayan sahne.
6. Vigil'e opsiyonel duyular: --camera ile imleç yerine yüzümü izlesin, yaklaşınca tepki versin; --mic ile yüksek sese irkilsin.
7. Testler sahte sinyallerle; cihaz gerektirenler skip.

Kamera ve mikrofon yokken her şey eskisi gibi çalışmalı. Tag'i ben onayladıktan sonra koy. Türkçe özet yaz.
```

**Senin kontrolün:** Vigil'i `--camera` ile aç, sağa sola yürü. Göz seni izliyor mu? Bu, stantta veya topluluk etkinliğinde gösterilecek demo.

---

## Prompt 7 — Oyun: Watcher (v0.7)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Game (v0.7). Yeni bir oyun motoru yazma; var olan Scene, react ve audio üstüne ince bir katman ekle.

Yapılacaklar:
1. game/: eylem eşlemesi (tuş → eylem), glyph sprite'lar, daire ve AABB çarpışması, sahne geçişleri (menu, play, game_over). Bu klasörü DESIGN §17'ye ekle.
2. games/watcher.py: Vigil'in gözü odayı izliyor. Göz sana bakmıyorken ilerle, bakarken dur. Oyuncu sesle veya nesne fırlatarak gözün dikkatini başka yere çekebilsin. Gözün zihni Vigil'in mind.py'sini kullansın; öfkelendikçe daha az tahmin edilebilir olsun ama her tehlike önceden okunabilir bir işaret versin.
3. Üç seviye, hızlı yeniden başlama, skor. Öğretici metin yerine ilk seviye mekaniği kendisi öğretsin.
4. Kayıt ve export oyunda da çalışsın.
5. Testler: çarpışma, görülme kuralı, seviyelerin scripted input ile bitirilebilir olması.

Önce tek seviyelik gri prototip yap ve durup oynamamı bekle. Eğlenceliyse devam ederiz.
Tag'i ben onayladıktan sonra koy. Türkçe özet yaz.
```

**Senin kontrolün:** Prototipte dürüst ol. Eğlenceli değilse üstüne grafik ekletme, kuralı değiştir. Bunu sohbette konuşalım.

---

## Prompt 8 — Yayın (v1.0)

```
CLAUDE.md ve docs/DESIGN.md dosyalarını oku. Bu aşama: Release (v1.0).

Yapılacaklar:
1. README: en üstte gerçek bir oturumdan alınmış kısa GIF (8 MB altı), iki cümlelik tanım, kurulum, 25 satırlık etkileşimli örnek sahne, galeri, mimari diyagramı. Etkileşim GIF'te açıkça görünsün.
2. docs/SCENES.md: sıfırdan etkileşimli sahne yazma rehberi (update/render ayrımı, jestler, yaylar, ruh hali, ses, kayıt).
3. Windows build: Vigil ve Watcher'ı Python kurmadan açılan paket yap (PyInstaller veya daha uygun bir araç; gerekçesini yaz). Font, shader ve sahneler pakete dahil olsun. İmzasız exe için Windows'un gösterebileceği uyarıyı README'de açıkla.
4. GitHub Actions: Windows ve Ubuntu'da ruff + pytest. GPU, ses ve kamera testleri skip.
5. Kod temizliği, DESIGN'ı kodla eşitle, public API'yi gözden geçir.
6. Release notlarını ve LinkedIn/CV için 2-3 cümlelik İngilizce açıklamayı taslak olarak ver.

Push, tag ve GitHub Release'i ben onaylamadan yapma. Türkçe özet yaz.
```

**Senin kontrolün:** Exe'yi Python kurulu olmayan bir bilgisayarda aç. Açılıyorsa v1.0 hazır.
