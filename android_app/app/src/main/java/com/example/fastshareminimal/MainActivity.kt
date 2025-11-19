package com.example.fastshareminimal

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.cardview.widget.CardView
import android.view.animation.AccelerateDecelerateInterpolator
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.documentfile.provider.DocumentFile
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.FileOutputStream
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import org.json.JSONObject
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread
import kotlin.random.Random

class MainActivity : AppCompatActivity() {

    private lateinit var edtIp: EditText
    private lateinit var edtPort: EditText
    private lateinit var btnPickAndSend: Button
    private lateinit var btnScanQr: Button
    private lateinit var btnConnect: Button
    private lateinit var btnReceive: Button
    private lateinit var btnChooseFolder: Button
    private lateinit var btnHistory: ImageButton
    private lateinit var imgAndroidQr: ImageView
    private lateinit var txtFolder: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var txtSpeed: TextView
    private lateinit var txtStatus: TextView

    private val REQ_PICK_FILE = 1001
    private val REQ_CAMERA = 1002

    private var androidServer: AndroidTransferServer? = null
    private var receiveDirUri: Uri? = null

    private var peerIp: String? = null
    private var peerPort: Int = 50510

    private val receivedFiles = mutableListOf<ReceivedFile>()

    // Activity Result launcher for QR scanning
    private val qrLauncher = registerForActivityResult(ScanContract()) { result ->
        if (result.contents != null) {
            handleQrResult(result.contents)
        } else {
            Toast.makeText(this, "Scan cancelled", Toast.LENGTH_SHORT).show()
        }
    }

    // Folder picker for received files
    private val dirPickerLauncher = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
            try {
                contentResolver.takePersistableUriPermission(uri, flags)
            } catch (_: Exception) {
            }
            receiveDirUri = uri
            saveReceiveFolder(uri)
            updateFolderLabel()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        edtIp = findViewById(R.id.edtIp)
        edtPort = findViewById(R.id.edtPort)
        btnPickAndSend = findViewById(R.id.btnPickAndSend)
        btnScanQr = findViewById(R.id.btnScanQr)
        btnConnect = findViewById(R.id.btnConnect)
        btnReceive = findViewById(R.id.btnReceive)
        btnChooseFolder = findViewById(R.id.btnChooseFolder)
        btnHistory = findViewById(R.id.btnHistory)
        imgAndroidQr = findViewById(R.id.imgAndroidQr)
        txtFolder = findViewById(R.id.txtFolder)
        progressBar = findViewById(R.id.progressBar)
        txtSpeed = findViewById(R.id.txtSpeed)
        txtStatus = findViewById(R.id.txtStatus)

        btnPickAndSend.setOnClickListener {
            pickFile()
        }

        btnScanQr.setOnClickListener {
            startQrScanWithPermission()
        }

        btnConnect.setOnClickListener {
            testConnection()
        }

        btnReceive.setOnClickListener {
            toggleAndroidReceiver()
        }

        btnChooseFolder.setOnClickListener {
            dirPickerLauncher.launch(null)
        }

        btnHistory.setOnClickListener {
            showReceivedFilesDialog()
        }

        loadReceiveFolder()

        // Simple entrance animations for cards
        val cardConn: CardView = findViewById(R.id.cardConnection)
        val cardActions: CardView = findViewById(R.id.cardActions)
        animateCard(cardConn, 0)
        animateCard(cardActions, 100)
    }

    private fun pickFile() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        }
        startActivityForResult(intent, REQ_PICK_FILE)
    }

    private fun testConnection() {
        val ip = edtIp.text.toString().trim()
        val port = edtPort.text.toString().toIntOrNull() ?: 50510
        if (ip.isEmpty()) {
            Toast.makeText(this, "Enter PC IP or scan QR first", Toast.LENGTH_SHORT).show()
            return
        }

        txtStatus.text = "Status: Connecting to $ip:$port..."

        thread {
            try {
                Socket().use { socket ->
                    socket.connect(InetSocketAddress(ip, port), 2000)
                }
                runOnUiThread {
                    txtStatus.text = "Status: Connected to $ip:$port"
                    btnConnect.text = "Connected"
                    btnConnect.isEnabled = false
                    btnConnect.setBackgroundTintList(
                        android.content.res.ColorStateList.valueOf(
                            android.graphics.Color.parseColor("#22C55E")
                        )
                    )
                }
            } catch (e: Exception) {
                runOnUiThread {
                    txtStatus.text = "Status: Connection failed: ${e.message}"
                    txtSpeed.text = "Error: ${e.message}"
                    btnConnect.text = "Not connected"
                    btnConnect.isEnabled = false
                    btnConnect.setBackgroundTintList(
                        android.content.res.ColorStateList.valueOf(
                            android.graphics.Color.parseColor("#4B5563")
                        )
                    )
                }
            }
        }
    }

    private fun startQrScanWithPermission() {
        val hasCamera = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
        if (hasCamera) {
            startQrScan()
        } else {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.CAMERA), REQ_CAMERA)
        }
    }

    private fun startQrScan() {
        val options = ScanOptions().apply {
            setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            setPrompt("Scan QR code")
            setBeepEnabled(false)
            // Lock to current (portrait) orientation so the camera is vertical.
            setOrientationLocked(true)
        }
        qrLauncher.launch(options)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_CAMERA && grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            startQrScan()
        } else if (requestCode == REQ_CAMERA) {
            Toast.makeText(this, "Camera permission is required to scan QR", Toast.LENGTH_SHORT).show()
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_PICK_FILE && resultCode == RESULT_OK) {
            val uris = mutableListOf<Uri>()
            val clip = data?.clipData
            val single = data?.data

            if (clip != null) {
                for (i in 0 until clip.itemCount) {
                    clip.getItemAt(i).uri?.let { uris.add(it) }
                }
            } else if (single != null) {
                uris.add(single)
            }

            for (uri in uris) {
                sendFile(uri)
            }
        }
    }

    private fun handleQrResult(text: String) {
        val raw = text.trim()

        var ip: String? = null
        var port: Int? = null

        // 1) Try JSON payload: {"ip": "192.168.1.6", "port": 50510, ...}
        try {
            val json = JSONObject(raw)
            ip = json.optString("ip", null)
            if (json.has("port")) {
                port = json.optInt("port")
            }
        } catch (_: Exception) {
            // ignore, we'll try regex-based parsing below
        }

        // 2) Regex: extract IPv4 and port from arbitrary text/JSON
        if (ip == null) {
            val ipRegex = Regex("""(\d{1,3}(?:\.\d{1,3}){3})""")
            val match = ipRegex.find(raw)
            if (match != null) {
                ip = match.value
            }
        }

        if (port == null) {
            // Prefer "port": 50510 pattern
            val portRegex = Regex(""""port"\s*:\s*(\d+)""")
            val match = portRegex.find(raw)
            if (match != null) {
                port = match.groupValues[1].toIntOrNull()
            } else if (ip != null) {
                // Fallback: digits after colon following the IP
                val idx = raw.indexOf(ip!!)
                if (idx != -1) {
                    val after = raw.substring(idx + ip.length)
                    val colonIdx = after.indexOf(':')
                    if (colonIdx != -1) {
                        val digits = after.substring(colonIdx + 1).takeWhile { it.isDigit() }
                        port = digits.toIntOrNull()
                    }
                }
            }
        }

        if (ip == "127.0.0.1") {
            Toast.makeText(
                this,
                "QR contains 127.0.0.1 (localhost). Make sure the other Android is on Wi‑Fi or hotspot and generated a new QR.",
                Toast.LENGTH_LONG
            ).show()
            return
        }

        if (ip == null) {
            Toast.makeText(this, "Could not parse IP from QR", Toast.LENGTH_LONG).show()
            return
        }

        // Fill the IP/port fields from QR.
        edtIp.setText(ip)
        if (port != null && port != 0) {
            edtPort.setText(port.toString())
        }

        // Auto-connect using the filled IP/port, and let the Connect button reflect status.
        txtStatus.text = "Status: QR scanned. Connecting..."
        testConnection()
    }

    private fun getLocalIp(): String? {
        // Try UDP-based trick to get a LAN IP (works for Wi‑Fi/hotspot without real internet).
        try {
            java.net.DatagramSocket().use { s ->
                s.connect(java.net.InetSocketAddress("8.8.8.8", 80))
                val ip = s.localAddress?.hostAddress
                if (!ip.isNullOrBlank() && ip != "127.0.0.1") return ip
            }
        } catch (_: Exception) {
        }

        // Fallback: walk all network interfaces and pick the first non-loopback IPv4.
        try {
            val ifaces = java.net.NetworkInterface.getNetworkInterfaces()
            for (ni in ifaces) {
                val addrs = ni.inetAddresses
                for (addr in addrs) {
                    if (!addr.isLoopbackAddress && addr is java.net.Inet4Address) {
                        val ip = addr.hostAddress
                        if (!ip.isNullOrBlank() && ip != "127.0.0.1") return ip
                    }
                }
            }
        } catch (_: Exception) {
        }

        return null
    }

    private fun showAndroidQr() {
        val ip = getLocalIp()
        if (ip.isNullOrBlank()) {
            Toast.makeText(
                this,
                "Could not detect a LAN IP. Connect to Wi‑Fi or hotspot and try again.",
                Toast.LENGTH_LONG
            ).show()
            return
        }

        val payload = JSONObject().apply {
            put("ip", ip)
            put("port", 50510)
            put("os", "Android")
            put("name", "Android Device")
        }.toString()

        val size = 400
        val bits = QRCodeWriter().encode(payload, BarcodeFormat.QR_CODE, size, size)
        val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.RGB_565)
        for (x in 0 until size) {
            for (y in 0 until size) {
                bmp.setPixel(x, y, if (bits[x, y]) 0xFF000000.toInt() else 0xFFFFFFFF.toInt())
            }
        }
        imgAndroidQr.setImageBitmap(bmp)
    }

    private fun saveReceiveFolder(uri: Uri) {
        getSharedPreferences("fastshare_prefs", MODE_PRIVATE)
            .edit()
            .putString("receive_dir_uri", uri.toString())
            .apply()
    }

    private fun loadReceiveFolder() {
        val s = getSharedPreferences("fastshare_prefs", MODE_PRIVATE)
            .getString("receive_dir_uri", null)
        receiveDirUri = s?.let { Uri.parse(it) }
        updateFolderLabel()
    }

    private fun updateFolderLabel() {
        txtFolder.text = if (receiveDirUri != null) {
            val root = try {
                DocumentFile.fromTreeUri(this, receiveDirUri!!)
            } catch (_: Exception) {
                null
            }
            val name = root?.name ?: "custom"
            "Folder: $name"
        } else {
            "Folder: app private storage (FastShareReceived)"
        }
    }

    private fun animateCard(card: CardView, delay: Long) {
        card.alpha = 0f
        card.translationY = 40f
        card.animate()
            .alpha(1f)
            .translationY(0f)
            .setStartDelay(delay)
            .setDuration(350)
            .setInterpolator(AccelerateDecelerateInterpolator())
            .start()
    }

    private fun sendFile(uri: Uri) {
        val ip = edtIp.text.toString().trim()
        if (ip.isEmpty()) {
            txtSpeed.text = "Enter PC IP first"
            return
        }
        val port = edtPort.text.toString().toIntOrNull() ?: 50510

        val (name, size) = resolveFileMeta(uri)
        progressBar.progress = 0
        txtSpeed.text = "Speed: 0 MB/s"

        // Random 32-byte AES key
        val aesKey = ByteArray(32).also { Random.nextBytes(it) }

        thread {
            try {
                Socket(ip, port).use { socket ->
                    val out = DataOutputStream(socket.getOutputStream())

                    // 1) Send AES key first (PC/Android TransferServer expects 32 bytes)
                    out.write(aesKey)
                    out.flush()

                    // 2) Send JSON header length + header
                    val headerJson = """{
                        "fileName": "$name",
                        "fileSize": $size,
                        "deviceName": "Android",
                        "deviceOs": "Android"
                    }""".trimIndent().toByteArray()

                    out.writeInt(headerJson.size)
                    out.write(headerJson)
                    out.flush()

                    // 3) Send file in chunks, AES-GCM encrypted
                    contentResolver.openInputStream(uri)?.use { input ->
                        val buffered = BufferedInputStream(input)
                        val buf = ByteArray(1024 * 1024) // 1 MiB
                        var sent = 0L
                        val start = System.nanoTime()

                        while (true) {
                            val read = buffered.read(buf)
                            if (read <= 0) break
                            val chunk = buf.copyOf(read)
                            val enc = aesEncrypt(aesKey, chunk)
                            out.writeInt(enc.size)
                            out.write(enc)
                            sent += read

                            val pct = if (size > 0) ((sent * 100) / size).toInt() else 0
                            val elapsedSec = (System.nanoTime() - start) / 1_000_000_000.0
                            val mbps = if (elapsedSec > 0) (sent * 8.0 / 1_000_000.0) / elapsedSec else 0.0

                            runOnUiThread {
                                progressBar.progress = pct
                                txtSpeed.text = String.format("Speed: %.2f MB/s", mbps)
                                txtStatus.text = "Sending $name: $pct%"
                            }
                        }
                        out.flush()

                        // Mark completion with final stats
                        val totalSec = (System.nanoTime() - start) / 1_000_000_000.0
                        val finalMbps = if (totalSec > 0) (sent * 8.0 / 1_000_000.0) / totalSec else 0.0
                        runOnUiThread {
                            progressBar.progress = 100
                            txtSpeed.text = String.format("Completed: %.2f MB/s", finalMbps)
                            txtStatus.text = "Completed sending $name"
                        }
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    txtSpeed.text = "Error: ${e.message}"
                    txtStatus.text = "Error while sending: ${e.message}"
                }
            }
        }
    }

    private fun resolveFileMeta(uri: Uri): Pair<String, Long> {
        var name = "file"
        var size = 0L
        contentResolver.query(uri, null, null, null, null)?.use { cursor ->
            val nameIdx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            val sizeIdx = cursor.getColumnIndex(OpenableColumns.SIZE)
            if (cursor.moveToFirst()) {
                if (nameIdx >= 0) name = cursor.getString(nameIdx)
                if (sizeIdx >= 0) size = cursor.getLong(sizeIdx)
            }
        }
        return name to size
    }

    private fun aesEncrypt(key: ByteArray, plaintext: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        val iv = ByteArray(12).also { Random.nextBytes(it) }
        val keySpec = SecretKeySpec(key, "AES")
        val gcm = GCMParameterSpec(128, iv)
        cipher.init(Cipher.ENCRYPT_MODE, keySpec, gcm)
        val ct = cipher.doFinal(plaintext)
        return iv + ct
    }

    fun aesDecrypt(key: ByteArray, ciphertext: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        val iv = ciphertext.copyOfRange(0, 12)
        val ct = ciphertext.copyOfRange(12, ciphertext.size)
        val keySpec = SecretKeySpec(key, "AES")
        val gcm = GCMParameterSpec(128, iv)
        cipher.init(Cipher.DECRYPT_MODE, keySpec, gcm)
        return cipher.doFinal(ct)
    }

    private fun showReceivedFilesDialog() {
        if (receivedFiles.isEmpty()) {
            Toast.makeText(this, "No files received yet", Toast.LENGTH_SHORT).show()
            return
        }

        val builder = androidx.appcompat.app.AlertDialog.Builder(this)
        builder.setTitle("Received files")

        val container = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(32, 16, 32, 16)
        }

        val scroll = android.widget.ScrollView(this)
        scroll.addView(container)

        val dateFormat = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.getDefault())

        for (entry in receivedFiles.asReversed()) {
            val tv = TextView(this).apply {
                textSize = 11f
                setTextColor(android.graphics.Color.parseColor("#E5E7EB"))
                val dateStr = dateFormat.format(java.util.Date(entry.timestamp))
                val sizeKb = entry.size / 1024.0
                val ext = entry.name.substringAfterLast('.', "").lowercase()
                text = "$dateStr  •  ${entry.name}  •  ${String.format("%.1f", sizeKb)} KB  •  $ext"
            }
            container.addView(tv)
        }

        builder.setView(scroll)
        builder.setPositiveButton("Close", null)
        builder.show()
    }

    fun addReceivedFile(name: String, size: Long, timestamp: Long) {
        receivedFiles.add(ReceivedFile(name, size, timestamp))
    }

    private fun toggleAndroidReceiver() {
        if (androidServer == null) {
            androidServer = AndroidTransferServer(
                context = this,
                destTreeUri = receiveDirUri,
                port = 50510,
                onProgress = { fileName, fileSize, bytesRecv, speedMbps ->
                    runOnUiThread {
                        val pct = if (fileSize > 0) ((bytesRecv * 100) / fileSize).toInt() else 0
                        progressBar.progress = pct
                        if (fileSize > 0 && bytesRecv >= fileSize) {
                            txtSpeed.text = String.format("Completed: %.2f MB/s", speedMbps)
                            txtStatus.text = "Completed receiving $fileName"
                        } else {
                            txtSpeed.text = String.format("Recv: %.2f MB/s", speedMbps)
                            txtStatus.text = "Receiving $fileName: $pct%"
                        }
                    }
                }
            )
            androidServer?.start()
            showAndroidQr()
            btnReceive.text = "Stop receiving"
            txtStatus.text = "Status: Android receiver listening on 50510"
        } else {
            androidServer?.stop()
            androidServer = null
            btnReceive.text = "Start receiving (Android/PC)"
            txtStatus.text = "Status: Not connected"
            // Hide QR when stopping receiving.
            imgAndroidQr.setImageDrawable(null)
        }
    }
}

data class ReceivedFile(val name: String, val size: Long, val timestamp: Long)

private class AndroidTransferServer(
    private val context: android.content.Context,
    private val destTreeUri: Uri?,
    private val port: Int = 50510,
    private val onProgress: (fileName: String, fileSize: Long, bytesRecv: Long, speedMbps: Double) -> Unit
) {
    @Volatile
    private var running = false
    private var serverSocket: ServerSocket? = null

    fun start() {
        if (running) return
        running = true
        thread {
            runServer()
        }
    }

    fun stop() {
        running = false
        try {
            serverSocket?.close()
        } catch (_: Exception) {
        }
    }

    private fun runServer() {
        try {
            serverSocket = ServerSocket(port)
            while (running) {
                val client = try {
                    serverSocket?.accept()
                } catch (_: Exception) {
                    null
                } ?: break

                thread {
                    handleClient(client)
                }
            }
        } catch (_: Exception) {
        }
    }

    private fun handleClient(socket: Socket) {
        socket.use { s ->
            val input = DataInputStream(BufferedInputStream(s.getInputStream()))
            try {
                // 1) AES key (32 bytes)
                val aesKey = ByteArray(32)
                input.readFully(aesKey)

                // 2) Header length + header JSON
                val headerLen = input.readInt()
                val headerBytes = ByteArray(headerLen)
                input.readFully(headerBytes)
                val headerJson = String(headerBytes, Charsets.UTF_8)
                val header = JSONObject(headerJson)
                val fileName = header.getString("fileName")
                val fileSize = header.getLong("fileSize")

                var bytesRecv = 0L
                val start = System.nanoTime()

                val outStream = if (destTreeUri != null) {
                    // Try to save into the user-selected tree URI.
                    val root = DocumentFile.fromTreeUri(context, destTreeUri)
                    val safeName = fileName.substringAfterLast('/')
                    val outDoc = root?.createFile("application/octet-stream", safeName)
                    if (outDoc == null) {
                        // Fallback to app private folder if we can't create in the chosen folder.
                        val dir = context.getExternalFilesDir("FastShareReceived") ?: context.filesDir
                        if (!dir.exists()) dir.mkdirs()
                        FileOutputStream(File(dir, safeName))
                    } else {
                        context.contentResolver.openOutputStream(outDoc.uri)
                    }
                } else {
                    val dir = context.getExternalFilesDir("FastShareReceived") ?: context.filesDir
                    if (!dir.exists()) dir.mkdirs()
                    FileOutputStream(File(dir, fileName))
                } ?: return

                outStream.use { os ->
                    val bufferedOut = BufferedOutputStream(os)
                    while (bytesRecv < fileSize) {
                        val encLen = try {
                            input.readInt()
                        } catch (_: Exception) {
                            break
                        }
                        val encChunk = ByteArray(encLen)
                        input.readFully(encChunk)
                        val chunk = (context as MainActivity).aesDecrypt(aesKey, encChunk)
                        bufferedOut.write(chunk)
                        bytesRecv += chunk.size

                        val elapsedSec = (System.nanoTime() - start) / 1_000_000_000.0
                        val speedMbps = if (elapsedSec > 0) (bytesRecv * 8.0 / 1_000_000.0) / elapsedSec else 0.0
                        onProgress(fileName, fileSize, bytesRecv, speedMbps)
                    }
                    bufferedOut.flush()

                    // Final progress update so UI can show 100% + completion state
                    val totalSec = (System.nanoTime() - start) / 1_000_000_000.0
                    val finalSpeed = if (totalSec > 0) (bytesRecv * 8.0 / 1_000_000.0) / totalSec else 0.0
                    onProgress(fileName, fileSize, bytesRecv, finalSpeed)

                    // Record completed received file in in-memory history.
                    if (bytesRecv >= fileSize) {
                        if (context is MainActivity) {
                            context.addReceivedFile(fileName, fileSize, System.currentTimeMillis())
                        }
                    }
                }

            } catch (_: Exception) {
            }
        }
    }
}
