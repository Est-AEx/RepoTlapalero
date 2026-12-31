package mx.tlapos.app.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.util.concurrent.Executors

/** Aviso al leer un código: vibra y suena un "bip" corto (para escanear sin mirar la pantalla). */
fun avisoLectura(ctx: Context) {
    try {
        val v = if (Build.VERSION.SDK_INT >= 31) (ctx.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager).defaultVibrator
        else @Suppress("DEPRECATION") ctx.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
        v.vibrate(VibrationEffect.createOneShot(60, VibrationEffect.DEFAULT_AMPLITUDE))
        ToneGenerator(AudioManager.STREAM_NOTIFICATION, 70).startTone(ToneGenerator.TONE_PROP_BEEP, 90)
    } catch (_: Exception) {}
}

/**
 * Vista de cámara que lee códigos de barras (EAN/UPC/Code128/QR). Un mismo código no se repite hasta pasados ``esperaMs``
 * (así no suma dos veces si la cámara se queda sobre la misma etiqueta). Cada lectura llama a ``alLeer``.
 */
@Composable
fun CamaraCodigos(activa: Boolean, alLeer: (String) -> Unit, modifier: Modifier = Modifier, esperaMs: Long = 1800) {
    val ctx = LocalContext.current
    val dueño = LocalLifecycleOwner.current
    val alLeerActual by rememberUpdatedState(alLeer)
    if (!activa) return
    AndroidView(modifier = modifier.clip(RoundedCornerShape(12.dp)), factory = { c ->
        val vista = PreviewView(c)
        val ejecutor = Executors.newSingleThreadExecutor()
        val opciones = BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_EAN_13, Barcode.FORMAT_EAN_8, Barcode.FORMAT_UPC_A, Barcode.FORMAT_UPC_E,
            Barcode.FORMAT_CODE_128, Barcode.FORMAT_CODE_39, Barcode.FORMAT_ITF, Barcode.FORMAT_QR_CODE).build()
        val lector = BarcodeScanning.getClient(opciones)
        val recientes = HashMap<String, Long>()
        val futuro = ProcessCameraProvider.getInstance(c)
        futuro.addListener({
            val proveedor = try { futuro.get() } catch (e: Exception) { return@addListener }      // sin cámara: el campo de texto sigue sirviendo
            val preview = Preview.Builder().build().also { it.surfaceProvider = vista.surfaceProvider }
            val analisis = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
            analisis.setAnalyzer(ejecutor) { proxy ->
                val media = proxy.image
                if (media == null) { proxy.close(); return@setAnalyzer }
                lector.process(InputImage.fromMediaImage(media, proxy.imageInfo.rotationDegrees))
                    .addOnSuccessListener { lista ->
                        val ahora = System.currentTimeMillis()
                        for (b in lista) {
                            val t = b.rawValue ?: continue
                            if (ahora - (recientes[t] ?: 0L) < esperaMs) continue
                            recientes[t] = ahora
                            vista.post { avisoLectura(c); alLeerActual(t) }
                            break
                        }
                    }
                    .addOnCompleteListener { proxy.close() }
            }
            try { proveedor.unbindAll(); proveedor.bindToLifecycle(dueño, CameraSelector.DEFAULT_BACK_CAMERA, preview, analisis) } catch (_: Exception) {}
        }, ContextCompat.getMainExecutor(c))
        vista
    }, onRelease = { try { ProcessCameraProvider.getInstance(ctx).get().unbindAll() } catch (_: Exception) {} })
}

/**
 * Panel de escaneo: cámara (si hay permiso) + campo para teclear o para un lector de pistola/Bluetooth (que "teclea" el código y da Enter).
 * ``alLeer`` recibe el texto crudo; quien lo usa decide qué hacer.
 */
@Composable
fun PanelEscaneo(alLeer: (String) -> Unit, modifier: Modifier = Modifier, camaraInicial: Boolean = true, alto: Int = 200) {
    val ctx = LocalContext.current
    var permiso by remember { mutableStateOf(ContextCompat.checkSelfPermission(ctx, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    var camara by remember { mutableStateOf(camaraInicial) }
    val pedir = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { permiso = it; if (!it) camara = false }
    LaunchedEffect(camara) { if (camara && !permiso) pedir.launch(Manifest.permission.CAMERA) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (camara && permiso) CamaraCodigos(true, alLeer, Modifier.fillMaxWidth().height(alto.dp))
        else if (camara && !permiso) Text("Se necesita permiso de cámara para escanear. Puedes teclear el código abajo.", color = MaterialTheme.colorScheme.error)
        var texto by remember { mutableStateOf("") }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(texto, { texto = it }, Modifier.weight(1f), label = { Text("Código de barras o interno") }, singleLine = true,
                keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(imeAction = ImeAction.Done),
                keyboardActions = androidx.compose.foundation.text.KeyboardActions(onDone = { if (texto.isNotBlank()) { alLeer(texto.trim()); texto = "" } }))
            Button({ if (texto.isNotBlank()) { alLeer(texto.trim()); texto = "" } }, Modifier.heightIn(min = 56.dp)) { Text("OK") }
        }
        TextButton({ camara = !camara }) { Text(if (camara) "Apagar cámara" else "Encender cámara") }
    }
}
