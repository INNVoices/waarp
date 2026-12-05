package local.waarp.android.data

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

/** Records baseline rule order only. No network requests or device control. */
class RegionAudit {
    val app = "org.example.waarpfixture"
    val privateProfile = TunnelProfile("private", "Private fixture", "Trojan", "192.0.2.10", 443,
        obj("type" to "trojan", "server" to "192.0.2.10", "server_port" to 443, "password" to "fixture").toString())
    fun data(ru:Boolean, revoked:Boolean=false) = AppData(profiles=listOf(privateProfile.copy(revoked=revoked)),
        routes=listOf(TrafficRoute("one","Fixture","app",app,"private")),
        settings=AppSettings(ruDirect=ru,lanDirect=true))
    fun static(ru:Boolean, revoked:Boolean=false) = JSONObject(RoutingCompiler.compile(data(ru,revoked)).json)
    fun rules(json:JSONObject, section:String) = json.getJSONObject(section).getJSONArray("rules").objects()
    fun List<JSONObject>.firstIndex(test:(JSONObject)->Boolean):Int = indexOfFirst(test).also { assertTrue("Missing expected rule",it>=0) }

    @Test fun staticRegionalDataAndDnsPrecedeKnownProtectedPackage() {
        for (section in listOf("route","dns")) {
            val rules=rules(static(true),section)
            val regional=rules.firstIndex { "ru" in it.stringList("domain_suffix") }
            val application=rules.firstIndex { app in it.stringList("package_name") }
            assertTrue(regional < application)
            assertEquals(if(section=="route") DIRECT else "local",rules[regional].getString(if(section=="route") "outbound" else "server"))
            println("baseline static $section regional=$regional application=$application")
        }
    }
    @Test fun staticRegionalDataAndDnsPrecedeRevokedPackageReject() {
        for (section in listOf("route","dns")) {
            val rows=rules(static(true,true),section)
            val regional=rows.firstIndex { "ru" in it.stringList("domain_suffix") }
            val reject=rows.firstIndex { app in it.stringList("package_name") && it.optString("action")=="reject" }
            assertTrue(regional < reject)
        }
    }
    @Test fun staticCleanDefaultDisablesRegionalExceptionButKeepsLanDirectAheadOfApp() {
        assertFalse(AppSettings().ruDirect)
        val rows=rules(static(false),"route")
        assertFalse(rows.any { "ru" in it.stringList("domain_suffix") })
        assertTrue(rows.firstIndex { it.optBoolean("ip_is_private") && it.optString("outbound")==DIRECT } < rows.firstIndex { app in it.stringList("package_name") })
    }
    @Test fun liveRegionalDataAndDnsPrecedeAppWhenEnabled() {
        val c=MobileLiveRouting.compile(data(true),"local.waarp.test",null,"/fixture",null,emptyMap())
        val plan=c.live!!
        val policy=JSONObject(c.json)
        val rows=rules(policy,"route")
        val regional=rows.firstIndex { "ru-direct" in it.stringList("rule_set") }
        val a=rows.firstIndex { it.stringList("rule_set").any { tag -> tag.startsWith("ra") && plan.files[tag]?.contains(app)==true } }
        assertTrue(regional<a)
        val dns=rules(policy,"dns")
        val dnsRegion=dns.firstIndex { "ru-direct" in it.stringList("rule_set") }
        val dnsApp=dns.firstIndex { it.stringList("rule_set").any { tag -> tag.startsWith("dns-") && plan.files[tag]?.contains(app)==true } }
        assertTrue(dnsRegion<dnsApp)
        assertEquals("local",dns[dnsRegion].getString("server"))
        assertTrue(plan.files.getValue("ru-direct").contains("\"ru\""))
        println("baseline live route regional=$regional app=$a; DNS regional=$dnsRegion app=$dnsApp")
    }
}
