# Muestras de formatos bancarios

Datos ficticios para probar el parser. Los formatos son aproximaciones (ver `docs/bancos.md`).

| Archivo | Codificación | Separador | Transacciones | Cargos | Suma de cargos |
|---|---|---|---|---|---|
| `bbva.csv` | UTF-8 con BOM | `,` | 10 | 9 | 3847.10 |
| `banorte.csv` | Latin-1 | `,` | 10 | 8 | 3791.15 |
| `santander.csv` | Latin-1 | `;` | 10 | 8 | 2995.14 |
| `nu.csv` | UTF-8 | `,` | 10 | 8 | 1579.50 |

Comprobación desde la raíz del repo (imprime archivo, transacciones y suma de cargos):

```bash
python3 -c "import csv; from decimal import Decimal as D; [print(n, len(t[h+1:]), sum(max(s*D(r[t[h].index(c)].replace(',','').strip('$') or '0'), 0) for r in t[h+1:])) for n,e,d,c,s in [('bbva','utf-8-sig',',','Cargo',1),('banorte','latin-1',',','Retiros',1),('santander','latin-1',';','Importe',-1),('nu','utf-8',',','Monto',-1)] for t in [list(csv.reader(open('data/samples/'+n+'.csv',encoding=e,newline=''),delimiter=d))] for h in [next(i for i,r in enumerate(t) if r and r[0].startswith('Fecha'))]]"
```
