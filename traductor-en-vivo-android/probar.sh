#!/bin/bash
# Prueba la app en el teléfono simulado
adb logcat -G 8M
adb shell settings put global hide_error_dialogs 1 # avisos del propio teléfono simulado, que va lento
for i in $(seq 24); do # espera a que termine de arrancar de verdad
  load=$(adb shell cat /proc/loadavg | cut -d. -f1); echo "carga $load"; [ "$load" -lt 5 ] && break; sleep 5
done
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null; sleep 5
gradle :pruebasonido:installDebug :app:connectedDebugAndroidTest --console=plain -q
code=$?
adb logcat -d -s PRUEBA:I AndroidRuntime:E sherpa-onnx:W | tail -80
adb logcat -d | grep -E "AudioRecord|AudioFlinger|APM|AudioPolicy|MediaProjection|Traductor|MediaFocus|r_submix" | grep -v "PRUEBA" | tail -90 | sed "s/^/SONIDO /"
exit $code
