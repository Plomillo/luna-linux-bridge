# M05 — Kernel y root filesystem

Estado: **INITRAMFS_BUILD_AND_QEMU_BOOT_ACCEPTANCE_PASS**  
Certificación: **NOT_CERTIFIED**

## Ruta operativa demostrada

- Se construye un rootfs mínimo con `/init`, `/bin/sh` y BusyBox estático.
- F01 genera un initramfs `newc (070701)` reproducible, manifiesto e inventario con SHA-256.
- M05 inspecciona el formato; M16 empaqueta el archivo y el manifiesto.
- La validación independiente vuelve a leer el CPIO, comprueba `/init`, su intérprete ejecutable y las dependencias ELF.
- QEMU arranca el kernel Linux x86_64 del runner con el initramfs generado, TCG, CPU `max`, 256 MiB y un vCPU. PID 1 emite `UF_M05_BOOT_OK` y apaga la máquina virtual.

## Evidencia CI

GitHub Actions run **#1226**, branch head `861d5f0341c6d13d123345727c12ec1832870eec`.

- Suite: **298/298 pruebas aprobadas**.
- Construcción newc y empaquetado M05/M16: **PASS**.
- Validación independiente del CPIO e intérprete: **PASS**.
- Boot QEMU: **PASS**, marcador `UF_M05_BOOT_OK` observado.
- Kernel SHA-256: `3d8ba4b1c3db27ba6cc078e00c9e05884cc1133f6ddead9908b9c2b8dd75d580`.
- Initramfs SHA-256: `be6b294d4b80db4e85fac9064c54a6b78c863976445b69cf8a6476c76425679e`.
- Evidencia `uf-m05-kernel-rootfs-boot-acceptance`, SHA-256: `5cb235043ede597c13a46672297282007b3e638ac349dffe22a77f9e9a61eebd`.

## Límites pendientes

El kernel usado es una imagen preinstalada del runner, identificada por SHA-256; no se compiló desde fuentes en esta prueba. El rootfs es mínimo y usa BusyBox estático. No se ha demostrado cierre completo de dependencias de una distribución, módulos externos, init de producción, matriz multi-arquitectura, arranque en hardware ni firmware. La prueba QEMU demuestra el arranque de este initramfs concreto, no la certificación integral de M05 o UF.
