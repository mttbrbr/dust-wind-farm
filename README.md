# Wind farm sfalsata: 50 turbine con DUST

Caso di studio parametrico in input nativo DUST, con rotori a lifting line,
scie libere a particelle e FMM. Include generazione della geometria,
esecuzione, postprocessing dei carichi di ciascun rotore, sonde di velocità,
visualizzazione VTK e confronto con un impianto allineato e una turbina isolata.

## Configurazione fisica

| Parametro | Valore |
|---|---:|
| Turbine | 50, disposte su 10 file × 5 colonne |
| Pale per turbina | 3, quindi 150 pale complessive |
| Diametro / altezza mozzo | 126 m / 90 m |
| Distanza tra file lungo vento | 7D = 882 m |
| Distanza trasversale | 5D = 630 m |
| Sfalsamento file alternate | 2.5D = 315 m |
| Vento uniforme | 8 m/s lungo +x |
| Densità | 1.225 kg/m³ |
| Tip speed ratio | 7 |
| Velocità angolare | 0.888889 rad/s ≈ 8.488 rpm |
| Periodo del rotore | 7.069 s |
| Distanza prima–ultima fila | 7.938 km |

Si interpreta «50 pale eoliche» come 50 aerogeneratori. I parametri sono in
`configs/study.json`. Le coordinate sono esportate in `layout.csv`, con file
e colonne numerate da zero; l'immagine `layout.svg` è uno schema in pianta.
Nel confronto allineato cambiano soltanto le coordinate trasversali delle file alternate.

Il rotore è **generico e didattico**, non il modello NREL 5 MW. La pala va da
0.08R a R; le corde alle cinque sezioni sono 3, 4, 3, 2 e 1 m.
Lo svergolamento è costruito da β(r)=atan[(2U/3)/(ωr)]−6°, utilizzando
la convenzione geometrica DUST `twist = −β`. Il fattore 2/3 serve soltanto
a costruire la geometria iniziale: il solver calcola l'induzione e le scie.
I riferimenti locali hanno asse z lungo +x globale, coincidente con l'asse
del rotore. Il riferimento dei carichi è fermo al mozzo, evitando momenti
calcolati rispetto all'origine del parco. La rotazione positiva e il vento +x
producono nei test una coppia estratta positiva.

## Ambiente Spack

L'installazione verificata è `dust-polimi@0.8.2-b`, hash `5gura6i`,
commit `b9e18655b76ac8ed0a2c0ae0c139676f02ef5958`, GCC 14.3.1.
Gli script Python usano soltanto la libreria standard, senza dipendenze pip.

```bash
# Se Spack non è già inizializzato, adatta il percorso alla tua installazione:
source /home/mttbrbr/spack/share/spack/setup-env.sh
source scripts/env.sh
spack find -lv dust-polimi
command -v dust_pre dust dust_post
```

Il caricamento vale nella shell corrente; per una nuova shell ripetere `source`.
Spack può dover scrivere il lock del suo database anche durante il caricamento.

## Verifica rapida

```bash
python3 scripts/study.py generate --layout isolated --profile smoke
python3 scripts/study.py generate --layout aligned --profile smoke
python3 scripts/study.py generate --layout staggered --profile smoke
python3 scripts/study.py run isolated-smoke
python3 scripts/study.py run aligned-smoke
python3 scripts/study.py run staggered-smoke
python3 scripts/study.py compare staggered-smoke aligned-smoke isolated-smoke \
    --allow-transient --output smoke-comparison.md
```

Questi tre casi sono già stati eseguiti in questo workspace. Il rapporto
in `reports/smoke-comparison.md` registra risultati reali, ma la durata di
0.393 s verifica soltanto il funzionamento. **La potenza iniziale e le
differenze tra layout non costituiscono una stima della produzione o delle
perdite di scia a regime.**

Il generatore e il runner impediscono di sovrascrivere un `Output` non vuoto.
Per ripetere un caso, archiviare la relativa cartella `runs/<caso>` e rigenerarlo.
Gli output binari e i log restano in `runs/`, escluso da Git; il rapporto di
verifica e i relativi CSV sono conservati in `reports/`.

## Studio delle interferenze

### Campagna sulla workstation da 64 GB

La campagna `workstation` è stata avviata con **24 thread**, con ordine
sfalsato → isolato → allineato. Al termine produce automaticamente
`reports/workstation-comparison.md` e conserva i CSV e i metadati in
`reports/workstation-results/`. Lo stato corrente è in
`runs/campaign-workstation/status.json`.

```bash
python3 scripts/campaign.py status
# Arresto esplicito, con conservazione dei checkpoint già scritti:
python3 scripts/campaign.py stop
```

Il profilo conserva 24 elementi radiali per pala, 120 passi per giro e
2.000 s fisici. Usa `fmm_panels = T`, scatole FMM da 1.008 m e sei livelli;
aggiorna la scia ogni tre passi (`ndt_update_wake = 3`), quindi ogni 0.177 s
o 9° del rotore, mantenendo il passo della geometria a 3°.
Questa scelta è una riduzione della risoluzione temporale della scia e
richiede un successivo confronto con aggiornamento a ogni passo.
La capacità è 44.819.280 particelle per i casi da 50 turbine; nessuna scia
viene intenzionalmente troncata per raggiungere questa capacità.
Gli output sono salvati ogni dieci giri (70.69 s) e alla fine, per contenere
l'occupazione del disco. La finestra finale contiene circa sette snapshot;
non è una campagna di carichi ad alta risoluzione temporale.

Ogni eseguibile ha un limite di spazio di indirizzamento di 54 GiB.
Il monitor ferma il caso se il disco libero scende sotto 16 GiB, conservando
i file già scritti. Questi limiti non equivalgono a una stima certificata
del picco di memoria: il monitor registra la memoria residente effettiva.
I casi vengono eseguiti in sequenza. Un caso fallito interrompe la campagna;
i risultati parziali vengono conservati e non sono trattati come completi.

Il benchmark iniziale da 36 passi, circa 2.12 s fisici, ha misurato:

| Thread | Tempo solver | RSS massimo del processo DUST |
|---|---:|---:|
| 12 | 76.81 s | circa 3.97 GiB |
| 24 | 62.02 s | circa 3.97 GiB |

Il miglioramento iniziale è circa il 19%; non è una previsione del costo
della simulazione completa, perché la popolazione delle particelle cresce.
Le misure e i relativi metadati sono in `reports/workstation-benchmark.json`.
Il limite superiore alla memoria disponibile può comunque rendere necessaria
una ripartenza da checkpoint; non si modificano automaticamente i parametri
fisici di un caso già in esecuzione.

Per avviare la stessa campagna su un'altra copia del progetto:

```bash
source scripts/env.sh
for layout in staggered isolated aligned; do
    python3 scripts/study.py generate --layout "$layout" --profile workstation
done
python3 scripts/campaign.py worker --threads 24
```

Il comando `worker` resta attivo per tutta la campagna: mantenerlo in un
terminale persistente se lo si avvia manualmente. Non avviarlo una seconda
volta quando il lock indica una campagna già attiva.

| Profilo | Durata | Passi/giro | Elementi radiali/pala | Output |
|---|---:|---:|---:|---:|
| smoke | 0.393 s | 72 | 8 | ogni passo |
| pilot | 70.686 s | 72 | 16 | ogni 12 passi |
| study | circa 2000 s | 120 | 24 | ogni giro |
| fine | circa 2000 s | 240 | 40 | ogni giro |

`pilot` serve a misurare costo e comportamento iniziale, non a studiare
le dieci file a regime. A U∞ il tempo di attraversamento è 992.25 s.
Il criterio preliminare richiede che l'inizio della media sia successivo a
1.5×992.25 + 10 periodi ≈ 1559 s. Il profilo `study` media l'ultimo 20%,
iniziando a circa 1600 s. È un criterio operativo, non una prova di regime:
velocità convettive inferiori possono richiedere una durata maggiore.
Per l'isolato il criterio è di 5 giri prima dell'inizio della media.

```bash
for layout in isolated aligned staggered; do
    python3 scripts/study.py generate --layout "$layout" --profile study
done
# Eseguire in un ambiente con risorse adeguate, dopo il pilot:
python3 scripts/study.py run isolated-study --threads 4
python3 scripts/study.py run aligned-study --threads 4
python3 scripts/study.py run staggered-study --threads 4
python3 scripts/study.py compare staggered-study aligned-study isolated-study
```

I casi `study` sono preparati; **le simulazioni lunghe non sono state eseguite**.
La capacità delle particelle è dimensionata al limite conservativo
`1.1 × N_turbine × 3 × N_elementi_pala × N_passi`, con il minimo del profilo.
Per 50 turbine `study` significa circa 134 milioni di slot: la memoria dei soli
dati di vorticità e posizione è già di vari GB e quella effettiva è molto maggiore.
Gli output HDF5 possono essere grandi. Non estrapolare il costo dalla verifica
di quattro passi: crescono particelle e interazioni. Prima della produzione
misurare il pilot e stimare RAM, spazio disco e tempo su una macchina HPC.
Gli slot vengono allocati anche quando non ancora occupati. La soglia evita
l'arresto prematuro per saturazione; se si aumenta durata o risoluzione, viene
ricalcolata automaticamente.

Il dominio conserva le particelle fino a 20D dopo l'ultima fila, con margini
laterali di 2D. Il FMM usa un unico cubo contenitore e sei livelli, evitando
l'allocazione di milioni di celle dovuta a molte scatole iniziali. Controllare
la sensibilità a dimensione del dominio, numero di livelli e grado multipolare.
Il raggio di regolarizzazione è 2 m, con stretching e diffusione attivi.

## Risultati e analisi

Ogni caso contiene:

- `dust_pre.in`, `blade.in`, `References.in`, `dust.in`, `dust_post.in`: input DUST.
- `case.json`: parametri, durata, capacità e SHA-256 delle polari.
- `execution.json`: eseguibili, codici di uscita, tempi e thread, nelle nuove esecuzioni.
- `Output/farm_res_*.h5`: serie temporale del solver.
- `Postpro/farm_loads_T*.dat`: carichi integrali delle tre pale, nel riferimento del mozzo.
- `Postpro/farm_hubs.dat`: velocità puntuali a 0.25D a monte di ciascun mozzo.
- `Postpro/farm_wake-*.vtu`: geometria e scie all'ultimo risultato, apribili in ParaView.
- `metrics.csv`, `summary.json`: indicatori per turbina e riepilogo.

In ParaView aprire il VTU, visualizzare i rotori come superficie e le particelle
come punti, colorando per vorticità. Le coordinate sono in metri e il vento
scorre lungo +x. Per una sequenza temporale modificare l'analisi `viz` in
`dust_post.in` scegliendo un intervallo e rilanciare `dust_post dust_post.in`.

Gli indicatori sono T=Fz locale, Q=Mz locale, P=Qω,
Ct=T/(½ρAU∞²), Cp=P/(½ρAU∞³), A=πR². I coefficienti sono normalizzati al
vento indisturbato anche per le turbine in scia. Sono calcolati anche
deviazione standard della potenza, differenza relativa delle medie tra le
due metà della finestra e deficit della sonda `1−ux/U∞`.
Quest'ultimo è puntuale, non una velocità equivalente mediata sul disco.

L'efficienza del parco è `ΣP/(50P_isolata)`; la perdita relativa è
`1−efficienza`. Il confronto include le medie per fila. Nessun rendimento
meccanico/elettrico è applicato; non si calcola AEP da un singolo vento.
Il confronto richiede lo stesso profilo e la stessa configurazione fisica,
e rifiuta risultati troppo brevi, salvo l'opzione esplicita `--allow-transient`.

```bash
# Modifica la finestra dopo una simulazione completata:
python3 scripts/study.py analyse staggered-study --average-from 1700
```

Prima di formulare conclusioni sulle scie richiedere almeno: serie di carico
stabili su più giri; deriva delle medie inferiore al 2%; confronto `study/fine`
su Cp, Ct e potenza per fila, idealmente entro il 3%; sensibilità a core,
FMM e dominio; verifica che le scie raggiungano tutte le file. Sono obiettivi
di controllo proposti, non risultati dimostrati da questo repository.

## Ipotesi e sviluppo successivo

Vento uniforme e stazionario, rotori rigidi, RPM fisso, nessun controllore,
torre, gondola, terreno, shear atmosferico o turbolenza ambientale imposti.
La diffusione del solver non sostituisce un modello calibrato della turbolenza
atmosferica. Le polari dell'esempio e la geometria generica limitano l'uso
quantitativo; per uno studio progettuale occorrono dati reali e validazione.
Un'eventuale riduzione a dischi attuatori richiederebbe una verifica separata
della formulazione DUST per rotori che estraggono energia.

Estensioni naturali: direzioni del vento, altri interassi e sfalsamenti,
yaw steering, curve operative reali, campagne di convergenza e confronto
con misure o un secondo solver. Non attribuire un vantaggio allo sfalsamento
prima del confronto convergente.

## Fonti

- [DUST: applicazioni, incluse turbine eoliche](https://www.dust.polimi.it/applications/).
- [Repository ufficiale DUST](https://public.gitlab.polimi.it/DAER/dust).
- Manuale e sorgenti della versione installata: `DUST_user_manual/content/solver.tex`,
  `preprocessor.tex`, `postprocessor.tex`; input dell'esempio `robin`.
- Provenienza e licenza delle polari: `assets/README.md` e `assets/DUST-LICENSE.md`.
