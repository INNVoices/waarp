package local.waarp.android.data

import org.junit.Assert.*
import org.junit.Test

class DeviceSecurityCatalogTest {
    private fun fixture(name: String) = requireNotNull(javaClass.classLoader?.getResourceAsStream(name)).use { it.readBytes() }

    @Test fun shippedCatalogIsPinnedAndHasNoExecutableRules() {
        val bytes = fixture("catalog.tsv")
        val shipped = requireNotNull(DeviceSecurityCatalog.verify(bytes))
        assertEquals(6, shipped.observations.size)
        assertTrue(shipped.rules.isEmpty())
        assertNull(DeviceSecurityCatalog.verify(bytes + byteArrayOf(10)))
    }

    @Test fun exactIdentityVersionExpiryAndDestination() {
        val fixture = fixture("catalog-fixture.tsv").toString(Charsets.UTF_8)
        val parsed = requireNotNull(DeviceSecurityCatalog.parse(fixture))
        assertEquals(1, parsed.observations.size)
        assertEquals(4, parsed.rules.size)
        val date = "2026-12-05"
        val (android, windows, exe, profile) = parsed.rules
        assertTrue(DeviceSecurityCatalog.matches(android, android.owner, date))
        assertTrue(DeviceSecurityCatalog.matches(profile, profile.owner, date))
        assertTrue(DeviceSecurityCatalog.matches(exe, exe.owner, date))
        assertTrue(DeviceSecurityCatalog.matches(windows, windows.owner, date, "collector.example.invalid"))
        for (rule in parsed.rules) {
            assertFalse(DeviceSecurityCatalog.matches(rule, null, date, rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner.copy(proof = "wrong"), date, rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner.copy(build = "unknown"), date, rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner.copy(identity = "other"), date, rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner, "2027-01-01", rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner, "2025-12-31", rule.destination))
            assertFalse(DeviceSecurityCatalog.matches(rule, rule.owner, "2026-02-30", rule.destination))
        }
        assertFalse(DeviceSecurityCatalog.matches(windows, windows.owner, date))
        assertFalse(DeviceSecurityCatalog.matches(windows, windows.owner, date, "api.example.invalid"))
        for (invalid in listOf(
            fixture.replaceFirst("catalog\t1", "catalog\t2"),
            fixture.replaceFirst("fixture-windows", "fixture-android"),
            fixture.replaceFirst("collector.example.invalid", "*.example.invalid"),
            fixture.replaceFirst("collector.example.invalid", "192.0.2.1"),
            fixture.replaceFirst("\twarn\t", "\tdirect\t"),
            fixture.replaceFirst("2026-01-01", "2026-02-30"),
            fixture.replaceFirst("1.2.3.4", "65536.2.3.4"),
            fixture.replaceFirst("synthetic functional check", ""),
            fixture.replaceFirst("\t1\n", "\t1\textra\n"),
            fixture.replace("\n", "\r\n"), fixture.dropLast(1)
        )) assertNull(DeviceSecurityCatalog.parse(invalid))
    }
}
