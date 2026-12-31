package mx.tlapos.app.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.ds by preferencesDataStore("tlapos")

/** Preferencias del dispositivo: dirección del servidor, token de la sesión y tema. Nada de datos del negocio: eso vive SOLO en el servidor. */
class Store(private val ctx: Context) {
    private val kServidor = stringPreferencesKey("servidor")
    private val kToken = stringPreferencesKey("token")
    private val kUsuario = stringPreferencesKey("usuario")
    private val kTema = stringPreferencesKey("tema")

    val servidor: Flow<String> = ctx.ds.data.map { it[kServidor] ?: "" }
    val tema: Flow<String> = ctx.ds.data.map { it[kTema] ?: "claro" }

    suspend fun leerServidor() = servidor.first()
    suspend fun leerToken(): String? = ctx.ds.data.first()[kToken]
    suspend fun leerUsuario(): String = ctx.ds.data.first()[kUsuario] ?: ""
    suspend fun guardarServidor(v: String) { ctx.ds.edit { it[kServidor] = normalizar(v) } }
    suspend fun guardarSesion(token: String?, usuario: String) { ctx.ds.edit { if (token == null) it.remove(kToken) else it[kToken] = token; it[kUsuario] = usuario } }
    suspend fun guardarTema(v: String) { ctx.ds.edit { it[kTema] = v } }

    companion object {
        /** "192.168.1.5:8000" → "http://192.168.1.5:8000" (red privada/VPN; el servidor no expone HTTPS por sí solo). */
        fun normalizar(v: String): String {
            val t = v.trim().trimEnd('/')
            if (t.isEmpty()) return ""
            return if (t.startsWith("http://") || t.startsWith("https://")) t else "http://$t"
        }
    }
}
