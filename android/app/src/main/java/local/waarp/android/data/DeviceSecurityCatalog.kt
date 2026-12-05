// SPDX-License-Identifier: GPL-3.0-or-later
package local.waarp.android.data

import android.content.Context
import java.security.MessageDigest
import java.time.LocalDate

data class CatalogIdentity(val platform: String, val kind: String, val identity: String, val proof: String, val build: String)
data class CatalogObservation(val id: String, val market: String, val kind: String, val label: String, val source: String)
data class CatalogRule(val id: String, val owner: CatalogIdentity, val from: String, val until: String,
    val action: String, val destination: String, val basis: String, val source: String, val control: String,
    val rollback: String, val revision: String)
data class SecurityCatalog(val observations: List<CatalogObservation>, val rules: List<CatalogRule>)

/** DSEC-003: closed local data contract, never an OS/network action. */
object DeviceSecurityCatalog {
    const val SHA256 = "92e46d60b49051c96be9bcb1a7e929487043aa8ee433a7fb7843edb20b71d700"
    private fun idOk(s: String) = Regex("[a-z0-9][a-z0-9-]{0,63}").matches(s)
    private fun hashOk(s: String) = Regex("[a-f0-9]{64}").matches(s)
    private fun nonempty(s: String) = s.isNotEmpty() && s.length <= 512 && s.trim() == s
    private fun sourceOk(s: String) = nonempty(s) && Regex("https://[A-Za-z0-9.-]+/[^\\s]*").matches(s)
    private fun decimal(s: String) = Regex("0|[1-9][0-9]{0,17}").matches(s)
    private fun dateOk(s: String) = Regex("[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}").matches(s) &&
        runCatching { LocalDate.parse(s).toString() == s }.getOrDefault(false)
    private fun domainOk(s: String) = s.length <= 253 && s.any { it in 'a'..'z' } &&
        '.' in s && s.split('.').all { Regex("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?").matches(it) }
    private fun identityOk(o: CatalogIdentity): Boolean {
        if (o.platform == "android") return o.kind == "android-package" &&
            Regex("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+").matches(o.identity) &&
            o.identity.length <= 255 && hashOk(o.proof) && decimal(o.build)
        if (o.platform != "windows" || !Regex("(?:0|[1-9][0-9]{0,4})(?:\\.(?:0|[1-9][0-9]{0,4})){3}").matches(o.build) ||
            o.build.split('.').any { it.toInt() > 65535 }) return false
        return if (o.kind == "windows-package") Regex("[A-Za-z0-9][A-Za-z0-9.-]{2,254}").matches(o.identity) && hashOk(o.proof)
        else o.kind == "windows-exe" && hashOk(o.identity) && o.proof == "-"
    }
    fun parse(input: String): SecurityCatalog? {
        if (input.length > 262144 || !input.endsWith('\n') ||
            input.any { it !in ' '..'~' && it != '\t' && it != '\n' }) return null
        val lines = input.dropLast(1).split('\n')
        if (lines.firstOrNull() != "catalog\t1" || lines.size > 2049) return null
        val ids = mutableSetOf<String>()
        val observations = mutableListOf<CatalogObservation>()
        val rules = mutableListOf<CatalogRule>()
        for (line in lines.drop(1)) {
            val f = line.split('\t')
            val id = f.getOrNull(1) ?: return null
            if (!idOk(id) || !ids.add(id)) return null
            when {
                f[0] == "observation" && f.size == 6 -> {
                    if (!Regex("[A-Z]{2}").matches(f[2]) || f[3] !in listOf("research", "compatibility", "historical") ||
                        !nonempty(f[4]) || !sourceOk(f[5])) return null
                    observations.add(CatalogObservation(id, f[2], f[3], f[4], f[5]))
                }
                f[0] == "rule" && f.size == 16 -> {
                    val owner = CatalogIdentity(f[2], f[3], f[4], f[5], f[6])
                    val action = f[9]
                    if (!identityOk(owner) || !dateOk(f[7]) || !dateOk(f[8]) || f[7] >= f[8] ||
                        action !in listOf("warn", "recommend-removal", "offer-profile", "block-connection") ||
                        (action == "offer-profile" && owner.platform != "android") ||
                        (if (action == "block-connection") !domainOk(f[10]) else f[10] != "-") ||
                        !nonempty(f[11]) || !sourceOk(f[12]) || !nonempty(f[13]) || !nonempty(f[14]) ||
                        !decimal(f[15]) || f[15] == "0") return null
                    rules.add(CatalogRule(id, owner, f[7], f[8], action, f[10], f[11], f[12], f[13], f[14], f[15]))
                }
                else -> return null
            }
        }
        return SecurityCatalog(observations.toList(), rules.toList())
    }
    /** The caller supplies verified OS identity, not display name. Region is never an input. */
    fun matches(rule: CatalogRule, owner: CatalogIdentity?, utcDate: String, destination: String? = null): Boolean =
        owner != null && dateOk(utcDate) && utcDate >= rule.from && utcDate < rule.until && owner == rule.owner &&
            (rule.action != "block-connection" || destination == rule.destination)

    fun verify(bytes: ByteArray): SecurityCatalog? {
        if (bytes.size > 262144) return null
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        return if (digest == SHA256) parse(bytes.toString(Charsets.UTF_8)) else null
    }
    fun load(context: Context): SecurityCatalog? = runCatching {
        context.assets.open("device-security/catalog.tsv").use { verify(it.readBytes()) }
    }.getOrNull()
}
