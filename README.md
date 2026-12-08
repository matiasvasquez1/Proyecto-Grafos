# La derrota del General P. Tardo — Proyecto de Grafos

Segundo proyecto de Estructuras de Datos (Universidad de Caldas).
Simulación en Pygame de la defensa de un corredor estratégico: un convoy enemigo
cruza un laberinto (grafo **GM**) y los soldados se mueven por una red elevada
(grafo **GE**) para destruirlo desde torres.

Equipo: Matías Vásquez, Manuel Estrada, Samuel Saldarriaga.

## Requisitos

- Python 3.10 o superior
- `pygame-ce` 2.5.8 o superior. Es la edición comunitaria de Pygame: se importa igual (`import pygame`)
  y, a diferencia de `pygame`, ya tiene versión para Python 3.14 en Windows.
- `tkinter` viene con Python y se usa solo para el selector de archivos.

## Instalación

```bash
py -m pip install -r requirements.txt
```

En Windows se usa `py`. En Linux o macOS, cambien `py` por `python3`.

## Ejecutar la aplicación

```bash
py main.py
```

1. **Cargar escenario** y elegir un JSON (por ejemplo `data/escenario_simple.json`).
2. Revisar el árbol mínimo y las torres en la pestaña **Plan**.
3. **Confirmar torres**. Desde aquí no se pueden mover.
4. En **Defensa**: comprar soldados, hacer clic en el origen (la base), elegir medio y
   soldados, hacer clic en la torre destino y presionar **Enviar**.
5. **Iniciar** el reloj. El convoy sale de la entrada después de `convoy_delay` segundos.

Controles del mapa: clic izquierdo selecciona, rueda hace zoom, clic derecho + arrastrar
mueve el mapa, barra espaciadora pausa, Esc limpia la selección y la tecla L muestra la leyenda.

Qué significa cada cosa en el mapa:

| En el mapa | Significado |
|---|---|
| Franjas cafés / naranjas | Corredores del laberinto (naranja = vigilado por una torre) |
| Línea roja punteada | Ruta que eligió el convoy |
| Círculo rojo con número | Convoy enemigo; el número son las máquinas vivas y la barra, su vida |
| Líneas grises | Caminos de los soldados (punteado = solo a pie o solo en moto) |
| Líneas blancas | Árbol mínimo que une las torres (Kruskal) |
| Líneas azules con `x/y` | Puentes y su resistencia (roja punteada = destruido) |
| Triángulo amarillo | Torre; los tres círculos de arriba son sus cupos |
| Cuadro azul `B` | Base, donde aparecen los soldados comprados |
| Círculo `H` | Helipuerto |
| Recuadro amarillo del panel | Último mensaje del sistema (se pone rojizo si hubo un error) |

## Ejecutar las pruebas

Desde la carpeta raíz del proyecto:

```bash
py -m unittest discover -s tests -t .
```

Las pruebas no abren Pygame: prueban estructuras, algoritmos, simulación y carga de JSON.

## Estructura

```
main.py                 Punto de entrada (abre Pygame)
src/structures/         Graph (lista de adyacencia), MinHeap, UnionFind, FifoQueue
src/algorithms/         BFS, Dijkstra, Kruskal, Floyd-Warshall, selección de torres, peligro
src/models/             Posiciones, caminos/puentes, corredores, soldados, enemigos, torres
src/simulation/         Game (fachada), reloj y eventos, convoy, transportes, presupuesto
src/persistence/        Carga y validación atómica del JSON
src/ui/                 Interfaz Pygame (mapa, panel, registro "Qué pasó")
tests/                  Pruebas unittest
data/                   Escenarios JSON (simple y complejo)
```

## Formato del JSON

```json
{
  "name": "Nombre del escenario",
  "params": {"max_towers": 3, "d0": 10, "alpha": 0.05, "beta": 0.02, "budget": 1200,
             "time_limit": 300, "convoy_delay": 30, "dt": 0.1, "engineers": 4},
  "ge": {
    "vertices": [{"id": "B", "x": 8, "y": 65, "type": "base"},
                 {"id": "T1", "x": 30, "y": 35, "type": "candidate",
                  "watch_radius": 18, "height": 10}],
    "edges": [{"id": "e01", "u": "B", "v": "T1", "foot": 8, "moto": 3,
               "bridge": {"max_resistance": 2, "rebuild_time": 25, "crew": 2}}]
  },
  "gm": {
    "entrance": "IN", "exit": "OUT",
    "vertices": [{"id": "IN", "x": 5, "y": 35}, {"id": "OUT", "x": 95, "y": 35}],
    "edges": [{"id": "c01", "u": "IN", "v": "OUT", "length": 90, "speed": 1.2}]
  },
  "convoy": {"tank": 3, "truck": 3, "robot": 5},
  "helicopters": [{"id": "HL1", "speed": 6, "cost": 150, "max_uses": 2, "home": "B"}]
}
```

- `type` de GE: `base`, `candidate`, `transit`, `helipad`. Debe haber exactamente una base.
- `foot` / `moto`: tiempo en segundos; si falta, ese medio no se permite en la arista.
- `bridge` es opcional: resistencia entera, tiempo de reconstrucción y personas (`crew`).
- Todos los parámetros de `params` son opcionales; los que falten toman el valor por defecto.
- Las coordenadas usan la misma unidad que los alcances de los soldados; `y` crece hacia abajo.
