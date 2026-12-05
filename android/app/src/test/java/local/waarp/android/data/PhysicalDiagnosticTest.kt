package local.waarp.android.data

import local.waarp.android.ui.ObservationResult
import org.junit.Assert.*
import org.junit.Test

class PhysicalDiagnosticTest {
    @Test fun physicalLinkStateIsNotTargetEvidence() {
        for (connected in listOf(true, false)) {
            val layers = NetworkTools.physicalStatusLayers(connected, "Wi-Fi")
            assertEquals(2, layers.size)
            assertEquals(if (connected) ObservationResult.OK else ObservationResult.FAILED, layers[0].result)
            assertEquals(ObservationResult.SKIPPED, layers[1].result)
            assertTrue(layers[1].detail.isNotBlank())
        }
    }
}
