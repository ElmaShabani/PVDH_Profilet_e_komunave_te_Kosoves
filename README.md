# Profilet e komunave të Kosovës

Projekt për përgatitjen dhe analizën e të dhënave demografike të komunave të Kosovës, bazuar në tabelën e ASK-së për popullsinë sipas vitit, komunës, llojit të vendbanimit, gjinisë dhe grupmoshës.

## Qëllimi dhe shtrirja

Kjo fazë përgatit të dhënat për analiza të mëtejshme. Ajo përfshin kontrollin e cilësisë, pastrimin, validimin, agregimin dhe krijimin e veçorive demografike. Përgatitja për modelim përfshin gjithashtu përzgjedhjen dhe standardizimin e veçorive dhe reduktimin e dimensionit me PCA.

Analizat e gjeneratave trajtohen në fazën 2 dhe dashboard-i interaktiv në fazën 3; grupimi i komunave (clustering) mbetet punë e ardhshme. Rezultatet e kësaj faze nuk duhen interpretuar si matje të drejtpërdrejta të emigrimit.

## Burimi i të dhënave

- **Publikuesi:** Agjencia e Statistikave të Kosovës (ASK)
- **Tabela:** `census2024_13`
- **Vitet:** 2011 dhe 2024
- **Ndarjet:** komuna, urban/rural, gjini dhe 18 grupmosha
- **Skedari burimor:** `data/raw/askdata.xlsx`
- **Informacioni i burimit dhe SHA-256:** `data/raw/source.json`
- **Faqja e ASK-së:** [Popullsia sipas llojit të vendbanimit, gjinisë dhe grupmoshës](https://askdata.rks-gov.net/pxweb/sq/ASKdata/ASKdata__Census%20population__1_Demographic_Characteristics/census2024_13.px/)

Skedari origjinal kontrollohet kundrejt hash-it të regjistruar para dhe pas ekzekutimit të workflow-së. Data origjinale e shkarkimit nuk është regjistruar.

## Përgatitja e mjedisit

Kërkohet Python dhe PowerShell në Windows. Nga direktoria kryesore e projektit, krijoni mjedisin virtual dhe instaloni varësitë:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Varësitë përcaktohen në `requirements.txt` (pandas, NumPy, openpyxl dhe matplotlib për grafikët).

## Ekzekutimi

Për të ekzekutuar të gjithë workflow-n për 2024:

```powershell
.\.venv\Scripts\python.exe run_phase1.py --year 2024
```

Për 2011:

```powershell
.\.venv\Scripts\python.exe run_phase1.py --year 2011
```

Viti i parazgjedhur është 2024. Skripti ekzekuton hapat në rend, ndalon nëse një hap dështon dhe në fund nis testet automatike. Përmbledhja dhe log-u ruhen te `results/phase1_summary_<viti>.txt` dhe `results/phase1_run_<viti>.txt`.

## Hapat e përpunimit

| Skripti | Përgjegjësia |
|---|---|
| `phase1/01_data_quality.py` | Auditimi fillestar i fletës Excel: madhësia, vlerat e zbrazëta, tipet, përsëritjet dhe përmbledhja e të dhënave bruto. |
| `phase1/02_preprocessing.py` | Heqja e rreshtave të titujve/shënimeve nga të dhënat analitike, kontrolli i strukturës, kthimi në format të gjatë dhe përcaktimi i tipeve. |
| `phase1/validate_data.py` | Krahasimi i çdo qelize të përpunuar me burimin dhe kontrolli i çelësave, kategorive dhe paralajmërimeve të mbulimit. |
| `phase1/03_aggregation.py` | Agregimi sipas komunës, vitit, vendbanimit dhe gjinisë, me tregues për plotësinë e qelizave. |
| `phase1/04_feature_preparation.py` | Përgatitja e dataset-it analitik, krijimi i grupeve 0–14, 15–64 dhe 65+ dhe i treguesve Boolean. |
| `phase1/05_demographic_features.py` | Llogaritja e popullsisë sipas grupmoshave dhe e treguesve demografikë. |
| `phase1/06_feature_scaling.py` | Përzgjedhja e veçorive për komunë, evidentimi i përjashtimeve dhe standardizimi për vitin e zgjedhur. |
| `phase1/07_pca.py` | Reduktimi i dimensionit me PCA përmes SVD-së; parazgjedhja ruan të paktën 90% të variancës. |

## Faza 2: përjashtuesit dhe eksplorimi i të dhënave

Faza 2 kërkon daljet e fazës 1 për të dy vitet, sepse detektimi i përjashtuesve bëhet për 2011 dhe 2024:

```powershell
.\.venv\Scripts\python.exe run_phase1.py --year 2011
.\.venv\Scripts\python.exe run_phase1.py --year 2024
.\.venv\Scripts\python.exe run_phase2.py
```

`run_phase2.py` ekzekuton me radhë përjashtuesit për të dy vitet, eksplorimin, grafikët dhe testet, dhe ndalon nëse një hap dështon. Përmbledhja ruhet te `results/phase2_summary.txt` dhe log-u te `results/phase2_run.txt`.

| Skripti | Përgjegjësia |
|---|---|
| `phase2/01_outlier_detection.py` | Detektimi i përjashtuesve me rregullin IQR (1.5 × IQR) për veçoritë e komunave. |
| `phase2/01b_outlier_treatment.py` | Shqyrtimi i përjashtuesve dhe mënjanimi i zbulimeve jo të sakta; nxjerr datasetin e pastruar. |
| `phase2/02_exploration.py` | Eksplorimi i të dhënave: statistika përmbledhëse dhe analiza multivariante, të lidhura me qëllimet e projektit. |
| `phase2/03_visualization.py` | Grafikët e eksplorimit (PNG) te `results/figures/`. |

### Mënjanimi i zbulimeve jo të sakta

Rregulli IQR në një mostër të vogël (34 komuna) shënon edhe vlera që janë vetëm pak përtej kufirit. Prandaj çdo vlerë e shënuar kontrollohet me dy hapa:

1. **Kontrolli me burimin:** vlera rillogaritet nga qelizat e validuara (`population_validated.csv`). Nëse nuk përputhet, është gabim përpunimi (`data_error`) dhe komuna hiqet nga dataseti i pastruar.
2. **Kontrolli robust:** z-score i modifikuar = 0.6745 × (x − mediana) / MAD. Nëse |z| > 3.5, përjashtuesi konfirmohet (`confirmed`): është vlerë reale e regjistrimit, mbetet në të dhëna dhe shënohet. Përndryshe zbulimi është pozitiv fals (`false_positive`) dhe hiqet nga lista e përjashtuesve.

Komunat me më pak se 5000 banorë shënohen me `small_population`, sepse te to përqindjet ndryshojnë shumë edhe nga pak njerëz. Ky shënim shërben vetëm për interpretim.

Daljet ruhen te `data/processed/outliers/`: `outlier_review_<vit>.csv` (vendimi dhe arsyeja për çdo zbulim), `confirmed_outliers_<vit>.csv` dhe `cleaned_features_<vit>.csv`. Raporti ruhet te `results/outlier_treatment_report_<vit>.txt`.

Eksplorimi përdor vetëm 34 komunat pa paralajmërim mbulimi në të dy regjistrimet dhe ndahet sipas qëllimeve:

1. **Gjeneratat:** çdo gjeneratë pesëvjeçare e vitit 2011 ndiqet 13 vjet më vonë në 2024 (p.sh. 0–4 → 13–17). Meqë 13 vjet nuk është shumëfish i 5-ës, madhësia e gjeneratës në 2024 vlerësohet si 2/5 e grupit më të ri dhe 3/5 e grupit më të vjetër që mbulon (supozohet shpërndarje e njëtrajtshme e moshave brenda grupit). Ruajtja (%) = gjenerata 2024 / gjenerata 2011 × 100.
2. **Raporti gjinor:** meshkuj për 100 femra sipas grupmoshave 15–24, 25–39, 40–64, 15–64 dhe 65+, të ndarë urban/rural, dhe sipas çdo grupmoshe pesëvjeçare në nivel Kosove.
3. **Plakja brenda komunave:** indeksi i plakjes dhe raporti i varësisë për urban, rural dhe total, ndryshimi 2011→2024 dhe një flamur eksplorues për komunat që në total duken të reja, por pjesa rurale plaket më shpejt.
0. **Statistika përmbledhëse:** për çdo tregues, sipas vitit dhe vendbanimit: n, mesatarja, devijimi standard, minimumi, kuartilet, mediana, maksimumi, IQR, koeficienti i variacionit (vetëm për vlera pozitive) dhe asimetria. Tabela shfaqet edhe në krye të raportit.
4. **Analiza multivariante:** matrica e profilit të komunave (bazë për clustering), korrelacionet Pearson dhe Spearman, çiftet me korrelacion të fortë (|r| ≥ 0.7) dhe tabela e kryqëzuar e ruajtjes së fëmijëve sipas shkallës së urbanizimit.

Kujdes gjatë interpretimit:

- Tetë komuna (Graçanicë, Hani i Elezit, Junik, Kllokot, Mamushë, Novobërdë, Partesh, Ranillug) nuk kishin popullsi urbane më 2011. Për to ndarja urban/rural nuk krahasohet mes viteve; rreshtat shënohen me `settlement_reclassified` dhe nuk renditen.
- Bazat me më pak se 1000 banorë shënohen me `small_base`. Për pjesët urbane ose rurale me më pak se 1000 banorë (p.sh. pjesa rurale e Junikut më 2024 ka 18 banorë), raportet dhe përqindjet nuk llogariten.
- Raporti gjinor kombëtar urban/rural llogaritet vetëm për komunat me klasifikim urban/rural të pandryshuar.
- Ndryshimi i gjeneratave përfshin emigrimin, migrimin e brendshëm, vdekshmërinë dhe ndryshimet në mbulimin e regjistrimit; është tregues indirekt i emigrimit.

Tabelat ruhen te `data/processed/exploration/`, raporti te `results/exploration_report.txt` dhe grafikët te `results/figures/`:

| Grafiku | Çfarë tregon |
|---|---|
| `01_indicator_distributions.png` | Boxplot-e të treguesve kryesorë, urban/rural, 2011 kundrejt 2024 |
| `02_retention_histograms.png` | Histogramet e ruajtjes së gjeneratave dhe të ndryshimit të popullsisë |
| `03_young_adult_retention.png` | Renditja e komunave sipas ruajtjes së gjeneratës 15–29 |
| `04_sex_ratio_by_age.png` | Raporti gjinor sipas grupmoshës, urban dhe rural, 2011 dhe 2024 |
| `05_ageing_urban_rural.png` | Plakja urbane kundrejt plakjes rurale brenda komunave |
| `06_correlation_heatmap.png` | Matrica e korrelacioneve Spearman |
| `07_scatter_matrix.png` | Matrica e grafikëve të shpërndarjes për katër veçori kryesore |

## Faza 3: vizualizimi i të dhënave

Dashboard-i është ndërtuar në Microsoft Power BI. Pas fazave 1 dhe 2, ekzekutoni:

```powershell
.\.venv\Scripts\python.exe phase3/01_build_dashboard.py
```

Hapni `phase3/powerbi/Profilet_e_komunave.pbip` në Power BI Desktop dhe klikoni **Refresh now**. Modeli ruan shtegun e plotë të dosjes `data/processed`, prandaj skripti duhet ekzekutuar përsëri në çdo kompjuter tjetër. Ekzekutimi i mbishkruan ndryshimet e bëra me dorë në projektin PBIP.

| Faqja | Përmbajtja |
|---|---|
| Përmbledhje | Treguesit kryesorë, popullsia sipas vitit dhe vendbanimit, ndryshimi sipas komunës, vegzat |
| Struktura | Piramida e moshave dhe raporti gjinor, me filtra për vitin, vendbanimin dhe komunën |
| Gjeneratat | Ruajtja e gjeneratave sipas gjinisë dhe komunës |
| Shumëdimensionale | Katër dimensione në një grafik me flluska dhe tabela me shkallë ngjyrash për pesë tregues |

Për shikim pa ekzekutuar skriptat, hapni `phase3/powerbi/Profilet_e_komunave.pbix`, që i ka të dhënat brenda. Mos klikoni **Refresh**, sepse ai kërkon CSV-të në kompjuterin ku u ndërtua.

### Vizualizimi sipas tipeve të të dhënave

| Tipi | Shembull | Grafiku | Arsyeja |
|---|---|---|---|
| Kategorik nominal | Komuna, gjinia, vendbanimi | Shtylla horizontale të renditura | Krahason kategori pa renditje natyrore |
| Kategorik ordinal | Grupmosha | Piramida e moshave, grafiku vijor | Ruan rendin e moshave |
| Numerik | Popullsia, përqindjet | Karta, histograme, boxplot | Tregon madhësinë dhe shpërndarjen |
| Kohor | 2011 dhe 2024 | Shtylla sipas vitit | Ka vetëm dy regjistrime, prandaj nuk vizatohet trend |
| Shumëdimensional | Profili i komunës | Flluska, tabela me shkallë ngjyrash, heatmap, scatter matrix | Lidh disa tregues njëherësh |

**Vizualizimi statik:** shtatë grafikët PNG të fazës 2, të kopjuar te `phase3/figures/`. **Vizualizimi interaktiv:** dashboard-i në Power BI, me filtra dhe filtrim mes grafikëve.

### Vegzat

1. [Tabela burimore në ASKdata](https://askdata.rks-gov.net/pxweb/sq/ASKdata/ASKdata__Census%20population__1_Demographic_Characteristics/census2024_13.px/)
2. [Agjencia e Statistikave të Kosovës](https://ask.rks-gov.net/)
3. [Kodi i projektit në GitHub](https://github.com/ElmaShabani/PVDH_Profilet_e_komunave_te_Kosoves)
4. [Tipet e vizualizimeve në Power BI](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-types-for-reports-and-q-and-a)

### Trajtimi i kërkesës për mostrimin

Skripti `phase1/08_sampling.py` përdoret vetëm për demonstrim dhe verifikim të shpejtë të funksionimit të workflow-it, duke krijuar një mostër të vogël të komunave për paraqitje dhe kontroll të ekzekutimit.

Kjo mostër nuk përdoret për analizat demografike, përgatitjen e veçorive, ose për modelimin. Për këto procese përdoren të gjitha regjistrimet e vlefshme të dataset-it, me përjashtim të rasteve kur zbatohen rregullat e dokumentuara të cilësisë dhe mbulimit të të dhënave.

Nuk është kryer mostër statistikore për analizën finale. Dataset-i i disponueshëm përdoret në tërësi për të ruajtur mbulimin e komunave, viteve, gjinive, vendbanimeve dhe kategorive demografike. Rreshtat e shfaqur në terminal janë vetëm parapamje të të dhënave dhe nuk përfaqësojnë mostër analitike.


## Rregullat dhe kufizimet e të dhënave

- Numërimet ruhen si numra të plotë të anulueshëm (`Int64`); viti si numër i plotë; etiketat si tekst.
- Vlerat e zbrazëta dhe shenja `:` trajtohen si mungesa; nuk imputohen dhe nuk kthehen në zero.
- Sipas shënimeve të burimit, katër komunat veriore nuk janë regjistruar më 2011. Vlerat zero të eksportuara për to paraqiten si të panjohura (`missing`), jo si popullsi zero.
- Pjesëmarrja në komunat veriore më 2024 është e paplotë. Numrat ruhen, por shoqërohen me paralajmërim.
- Agregimet shënojnë veçmas nëse qelizat burimore janë të plota; kjo nuk provon se mbulimi i regjistrimit është i plotë.
- Përqindjet dhe raportet mbeten të papërcaktuara kur mungon një vlerë e nevojshme ose emëruesi është zero.
- Totali me `settlement_type=all` është totali i komunës. Nuk duhet mbledhur përsëri me rreshtat urban dhe rural.
- PCA dhe standardizimi përshtaten veçmas për secilin vit. Prandaj, koordinatat e PCA-së dhe vlerat e standardizuara të viteve 2011 dhe 2024 nuk janë në të njëjtën bazë dhe nuk duhen krahasuar drejtpërdrejt.
- Përgatitja aktuale për modelim përjashton komunat me paralajmërime specifike të mbulimit dhe ruan arsyet e përjashtimit. Daljet e tjera analitike i mbajnë paralajmërimet.
- Ndryshimi i popullsisë mes dy regjistrimeve nuk mat drejtpërdrejt emigrimin; ndikohet edhe nga faktorë të tjerë dhe kufizimet e mbulimit.

## Daljet

Daljet e përpunuara ruhen nën `data/processed/`:

- `population.csv`, `population_coverage.csv`, `population_validated.csv`
- `aggregates/`: tabela të agreguara në nivele të ndryshme
- `analysis/population_analysis_ready.csv`
- `analysis/age_band_population.csv` dhe `analysis/demographic_indicators.csv`
- `modeling/`: veçoritë e përzgjedhura e të standardizuara, parametrat e standardizimit, komunat e përjashtuara dhe rezultatet e PCA-së

Raportet e cilësisë, përpunimit, agregimit, veçorive, validimit, standardizimit dhe PCA-së ruhen te `results/`. Skedarët e gjeneruar nën `data/processed/` dhe `results/` përjashtohen nga Git; workflow-ja i rigjeneron.

## Testet

Workflow-ja kryen testet me `unittest`. Për t’i nisur veçmas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Testet mbulojnë formulat dhe mungesat në treguesit demografikë, përzgjedhjen/standardizimin e veçorive, sjelljen e PCA-së dhe eksplorimin: peshat e gjeneratave, komunat e riklasifikuara, raportet gjinore, maskimin e bazave të vogla dhe statistikat përmbledhëse.