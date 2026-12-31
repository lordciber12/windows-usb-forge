<p align="center"><img src="assets/logo.png" alt="Logo de Windows USB Forge" width="128"></p>

# Windows USB Forge

[English](README.md) · **Español**

![Licencia: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)
![Plataforma: Windows | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)

Herramienta libre y de código abierto (MIT) para Windows y Linux que crea un **USB de instalación de Windows 10/11 a partir de una ISO oficial de Microsoft** y te dice **antes de instalar** si el PC está listo para Windows 11.

Sin telemetría, sin cuentas, sin credenciales, sin pagos. No incluye ninguna ISO de Windows ni herramientas de activación o claves.

> **Versión preliminar (v0.1.0).** Todo está cubierto por pruebas unitarias con ejecutores de comandos falsos y listas de dispositivos simuladas, más una prueba de humo de la GUI en una pantalla virtual. **No** se ha probado con un USB real, un PC con Windows real ni una ISO real de Microsoft. Consulta [Verificado vs NO verificado](#verificado-vs-no-verificado). Escribir un USB lo borra: usa primero la simulación (dry run).

## Características

- Asistente gráfico (Tkinter, español/inglés) con seis páginas: Bienvenida, Revisión del PC, ISO, USB, Crear, Listo. Línea de comandos para cada paso.
- Abre la página oficial de descargas de Microsoft (solo microsoft.com); la ISO la descargas tú.
- Comprobación SHA-256 contra el hash que pegas desde "Verifica tu descarga" de Microsoft.
- Informe de preparación para Windows 11: TPM 2.0, Arranque seguro, UEFI, RAM, almacenamiento, 64 bits, pista de CPU.
- Divide un `install.wim` de más de 4 GiB para que quepa en un USB FAT32 que arranca en cualquier PC UEFI.
- Selección segura del USB y confirmación escribiendo el id; simulación / dry run por defecto.
- Solo biblioteca estándar. Sin llamadas de red propias.

## Cómo funciona

1. **Consigue la ISO** en Microsoft (`open-download` o la página ISO de la GUI).
2. **Verifícala** pegando el SHA-256 de Microsoft.
3. **Revisa el PC** donde vas a instalar (`readiness`).
4. **Elige el USB** de la lista segura y escribe su id exacto.
5. **Crear**: tabla GPT, formato FAT32, copia del contenido de la ISO, división de `install.wim` si hace falta. Detalles: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) (en inglés).

## Capturas

Son renderizados reales de la GUI (etiqueta: **captura**) hechos en una pantalla virtual con `tools/screenshot.py`. Usan **datos simulados** (PC, ISO y unidades USB inventados); no se leyó nada de un PC ni de una ISO reales. Ninguna persona las ha revisado visualmente todavía.

| | |
|---|---|
| ![captura: Bienvenida](docs/screenshots/page-1-welcome.png) <br> captura: 1 Bienvenida | ![captura: Revisión del PC](docs/screenshots/page-2-readiness.png) <br> captura: 2 Revisión del PC |
| ![captura: ISO](docs/screenshots/page-3-iso.png) <br> captura: 3 ISO y hash | ![captura: USB](docs/screenshots/page-4-usb.png) <br> captura: 4 USB |
| ![captura: Crear](docs/screenshots/page-5-write.png) <br> captura: 5 Crear | ![captura: Listo](docs/screenshots/page-6-done.png) <br> captura: 6 Listo |

Las seis páginas tienen captura, así que no se incluyen maquetas. `tools/make_mockups.py` puede generar en `docs/mockups/` un SVG de relleno etiquetado ("mockup / ilustración, no es una captura") para cualquier página sin captura.

## Instalación

Python 3.8 o superior. Sin paquetes de terceros. La GUI necesita Tkinter y una pantalla; la línea de comandos no.

```
pip install .
python -m windows_usb_forge          # abre la GUI (igual que: windows-usb-forge gui)
```

También puedes ejecutarlo desde el repositorio sin instalar: `PYTHONPATH=src python -m windows_usb_forge`.

Escribir una unidad requiere **permisos de administrador (Windows) o root (Linux)**. La herramienta nunca se eleva sola: ábrela desde una terminal elevada o con `sudo`. La GUI arranca en modo simulación.

## Línea de comandos

Todos los comandos aceptan `--lang en|es`.

```
windows-usb-forge version
windows-usb-forge open-download --windows 11 [--open]     # muestra (o abre) la página de Microsoft
windows-usb-forge verify Win11.iso --sha256 <hash de Microsoft>
windows-usb-forge inspect Win11.iso [--wim RUTA] [--json]
windows-usb-forge readiness [--json]                      # ejecútalo EN el PC de destino
windows-usb-forge list-devices --iso Win11.iso [--all] [--json]
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash>          # simulación: solo muestra el plan
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash> --write  # te pide escribir /dev/sdb
windows-usb-forge write Win11.iso PhysicalDrive2 --sha256 <hash>    # id de dispositivo en Windows
windows-usb-forge gui
```

`write` exige `--sha256` o el explícito `--i-know-unverified`; un hash dado que no coincide siempre detiene la escritura. Otras opciones de `write`: `--force-split`, `--use-7z` (Linux: extraer en vez de montar), `--workdir`, `--allow-fixed-disk` (también en `list-devices`).

Códigos de salida: 0 ok · 1 error · 2 uso · 3 hash distinto · 4 sin comparar · 5 requiere admin/root · 6 confirmación fallida · 7 falta una herramienta · 8 dispositivo rechazado · 9 PC no listo (`readiness`).

`WINDOWS_USB_FORGE_SIMULATE=1` fuerza la simulación: los comandos se registran, nunca se ejecutan.

## Modelo de seguridad

- **Id del dispositivo escrito.** Antes de borrar nada escribes el id exacto (`/dev/sdb` o `PhysicalDrive2`). Sin valor por defecto, sin "sí a todo". La confirmación vale para ese único dispositivo.
- **Nunca el disco del sistema.** Todo lo que monte `/`, `/boot`, `/home`, swap o el medio en vivo, o esté apilado sobre ellos (LUKS/LVM); en Windows el disco de arranque/sistema y el que contiene la unidad del sistema. Nunca se ofrecen.
- **Se rechazan discos internos y unidades demasiado pequeñas** (mínimo 8 GB, o tamaño de la ISO más 512 MiB). Solo `--allow-fixed-disk` de la CLI anula la regla de discos internos; la GUI nunca lo hace.
- **Simulación primero.** `write` es simulación salvo que añadas `--write`. La GUI arranca con Simulación activada; en ese modo no se inicia ningún subproceso ni se abre ningún dispositivo. Una escritura real exige todo esto: simulación desactivada, sin `WINDOWS_USB_FORGE_SIMULATE`, confirmación escrita, herramientas necesarias y admin/root.
- **Comprobación contra el hash de Microsoft.** Pegas el valor de la página de Microsoft; la herramienta nunca inventa ni descarga hashes. Sin hash, debes aceptarlo explícitamente.
- **Sin telemetría ni red propia.** La única acción externa es abrir la página de Microsoft en tu navegador cuando lo pides, y solo se permite `https://*.microsoft.com`.
- **Sin ISO incluida, sin activación, sin claves.**

Los problemas de seguridad se reportan como indica [SECURITY.md](SECURITY.md) (en inglés).

## Preparación del PC y sus límites

`readiness` evalúa el **PC que ejecuta la herramienta**, así que ejecútalo en el PC donde vas a instalar (no en el que usas para crear el USB, salvo que sea el mismo). Cada punto es correcto / aviso / fallo con una solución en lenguaje sencillo. Solo informa de lo que pudo leer; los valores desconocidos son avisos, no suposiciones.

Límites: la lista completa de CPU compatibles de Microsoft **no se puede comprobar del todo**. La línea de CPU es una pista (núcleos, frecuencia, generación Intel, serie Ryzen) y puede fallar con modelos nuevos o raros. La RAM se compara con lo que informa el sistema (unos 3,6 GiB cuentan como 4 GB). Un buen informe no garantiza que Windows 11 se instale. La lectura de datos no se ha probado en un PC Windows real.

## install.wim de más de 4 GiB (FAT32)

FAT32 arranca en cualquier PC UEFI pero no admite archivos de 4 GiB o más. Si `sources/install.wim` es mayor (o se desconoce su tamaño), se divide en partes `install.swm` de 3800 MiB:

- **Linux:** `wimlib-imagex split` (paquete `wimtools` en Debian/Ubuntu, `wimlib-utils` en Fedora, `wimlib` en Arch). Otras herramientas de `write`: `parted`, `wipefs`, `mkfs.vfat` (dosfstools), `mount`/`umount`, `rsync`, y opcionalmente `7z` (`--use-7z`, y para `inspect`).
- **Windows:** `dism /Split-Image` (viene con Windows) y PowerShell (`Mount-DiskImage`, `robocopy`).

Los requisitos que falten se informan con pistas de instalación antes de cambiar nada. Un `install.esd` por encima del límite no se puede dividir y se rechaza. Un esquema NTFS + UEFI:NTFS evitaría la división, pero no está implementado.

## Sin evasión de TPM / Arranque seguro en v0.1

La herramienta solo **informa** de la preparación. No modifica `boot.wim`, no toca el registro ni evade los requisitos de TPM, Arranque seguro o CPU. Queda fuera del alcance de v0.1. Hoja de ruta: una opción documentada y voluntaria, con avisos claros, solo si el propietario lo decide.

## Verificado vs NO verificado

**Verificado** (ejecuciones de pruebas registradas): la suite de pruebas unitarias, que corre en simulación con ejecutores de comandos falsos y listas de dispositivos simuladas, y una prueba de humo de la GUI (recorre todas las páginas) con `xvfb-run`.

**NO verificado:**

- una escritura en un USB real
- un PC con Windows real (lectura de preparación, ruta de escritura en Windows)
- una ISO real de Microsoft
- ejecuciones reales de DISM, wimlib o 7z
- un arranque real desde el USB creado
- Python 3.8 (las pruebas se corrieron en un Python más nuevo)
- revisión visual humana de la GUI
- CI (la plantilla del flujo de trabajo no se ha ejecutado en GitHub)

## Antecedentes / por qué existe

Revisado el 30 dic 2026. Los demás son buenos en lo suyo; este proyecto apunta a un hueco, no a reemplazarlos.

- **Rufus** (GPL, solo Windows) es excelente en Windows. Crea USB de Windows, puede descargar ISO oficiales con su script Fido y tiene una opción "Instalación extendida de Windows 11" que evade algunos requisitos. No funciona en Linux.
- **Ventoy** guarda muchas ISO en un mismo USB y las arranca.
- **Microsoft Media Creation Tool** es oficial, solo Windows y sin evasión.
- **balenaEtcher** funciona mal con imágenes de Windows.

Windows USB Forge es MIT y multiplataforma (incluye Linux, con manejo de `install.wim` de más de 4 GiB), comprueba la ISO con el hash que muestra Microsoft e informa de la preparación del PC de destino.

## Hoja de ruta

- Evasión de TPM / Arranque seguro opcional y documentada (solo por decisión del propietario).
- Modo NTFS + UEFI:NTFS (sin dividir el WIM).
- Imágenes de Windows Server.
- ChromeOS Flex Maker.
- Linux Distro Burner.

## Contribuir

Consulta [CONTRIBUTING.md](CONTRIBUTING.md) (en inglés). Pruebas: `PYTHONPATH=src python -m unittest discover -s tests -t . -v` (con `xvfb-run -a` en Linux sin pantalla para incluir las pruebas de la GUI). Cambios: [CHANGELOG.md](CHANGELOG.md). Empaquetado: [docs/PACKAGING.md](docs/PACKAGING.md).

CI: hay una plantilla en `ci/github-workflows/tests.yml`; cópiala a `.github/workflows/tests.yml` para activarla (las herramientas de este repositorio no pueden escribir en `.github`).

## Apoya el proyecto

Libre y MIT. Si te sirve, puedes apoyarlo. Los enlaces aún no están configurados:

- GitHub Sponsors: TODO
- Ko-fi: TODO
- PayPal: TODO

(`ci/FUNDING.yml.example` es una plantilla; cópiala a `.github/FUNDING.yml` cuando haya cuentas reales.)

## Licencia

MIT. Copyright © 2026 Anthony Atencio / ElementX Corporation. Consulta [LICENSE](LICENSE).
