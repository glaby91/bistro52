# Bistro 001 — référence immuable

Conversion 004, commit `378ec35a5576cb291153ee9d6d5f3ce96e17a367`, [workflow 46325187163](https://github.com/glaby91/bistro52/actions/runs/46325187163), artifact 15335586743 (1 909 328 281 octets). Source originale v5.2 SHA256 `0d50e3c724c6c5da19f8eb99ad3f53e36fec37ffa2df9621f9ccf0603f3934e1`.

| Variante | Triangles JSON | Matériaux |
|---|---:|---:|
| Interior | 1043077 | 71 |
| Exterior | 2829226 | 132 |

Validation utilisateur : Bistro Interior chargé sous CSE WARP V17.033, LumaTrace BVH4, Z Escargot Object 008 GPU, Z Reflect OFF. Capture en exploration : 26,7 FPS, rendu 31,4 ms, RAM système 92 %, Ultra/MSAA 8x/anisotropie 16x affichés. Une capture, pas un benchmark normalisé ; GPU, consommation propre au processus, et nombre de triangles runtime non établis. Le premier rendu observé affichait 25333,5 ms. Exterior : contrôle structurel uniquement.

Ne jamais modifier ce package. Bistro 002 sera un overlay expérimental matériaux/lumières sur les mêmes géométries, avec empreintes des ressources inchangées. Aucun remaillage, aucun build WARP. Les cartes PBR et types de sources non supportés seront conservés dans des métadonnées d'authoring, pas présentés comme rendus. L'éclairage .pyscene devra être inspecté sans exécuter de script tiers. La transparence alpha n'est pas automatiquement du verre. Respect de la licence originale.
