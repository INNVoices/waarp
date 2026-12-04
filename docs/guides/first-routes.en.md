# Your first Waarp route

English · [Русский](first-routes.md)

Start with one personal connection and one app. Compare the same request through that connection and through **Direct**, then try a domain rule on its own.

## Before you start

Use the [1.0.0 preview installation guide](../INSTALL.md) to choose your EXE or APK and verify its checksum. If you have the Android r5 preview, keep the app and its data. The new APK uses a different signing certificate and needs a device without r5.

Have one profile from your own server or a provider you trust. Choose an HTTPS page you can open in the app you want to route. With Waarp **OFF**, make a request and note the result. If another VPN controls the system route, resolve that conflict before continuing. Leave other route rules disabled for this test.

## Route one application

**Windows**

1. Open **Connections** and use the **+ Connection** button to import your profile. Check that it appears among the saved connections.
2. On the home screen, choose **Selected only**. In **Routes**, add the browser's executable. Open **Choose a server**, pick the profile under **Saved**, and check that the new route card shows it.
3. Turn Waarp on with the main switch. Starting the Windows tunnel needs administrator permission. If the app asks for elevation, open the verified EXE with **Run as administrator** and review the system prompt.

**Android**

1. Open **Tunnels**, choose **Add tunnel** and import your profile. On the home screen, choose **Selected only**.
2. Open **Routes → Add route → App**. Find your test app by name or package name. Choose the imported profile under **Primary path**, leave the rule enabled and tap **Save route**.
3. Turn on the main switch and accept Android's VPN permission prompt. Apps sharing an Android UID also share its route.

## Compare a fresh request with Direct

Open the test page in the selected app using a fresh connection. A cached page or an already open connection can hide a route change. If needed, save your work, close the browser completely and reopen it.

Record the page result, the route shown in Waarp and any matching connection entry. Temporarily switch that app's route to **Direct**. On Android, tap **Save route**. Repeat the request and restore the personal profile when finished. Both paths can load the page. If you control the destination server, comparing the time and source address of each request in its logs can help identify which path it used.

## Try a domain on its own

Disable the app rule first. App rules take priority over domain rules, so an active browser rule would mask this test. Keep **Selected only**, add an **Address** rule and enter the hostname of the test page, without a path or credentials. Choose your personal profile. Check the resulting card on Windows or tap **Save route** on Android.

Make a new request to that hostname, then to an unrelated hostname outside your rules. Record each result. The domain rule includes subdomains. A sign-in service, video or image hosted under a different domain may take another path. On Windows, check whether a global exclusion applies to your target.

## Stop or report a problem

Use the main switch to turn Waarp **OFF**, wait for it to stop, then repeat the original request. Closing the Windows window can leave Waarp running in the tray.

If a request fails, use **Check connection** for the target. Record the last observed stage, such as DNS, TCP, TLS or HTTP, and its error. A [routing report](https://github.com/INNVoices/waarp/issues/new?template=routing.yml) should include the exact EXE or APK filename, OS version, which rule was enabled, expected and observed paths, and results with the profile, **Direct** and **OFF**. Remove keys, subscription URLs, personal addresses and raw profiles before posting.

[Preview release record and tested scope](../RELEASES.md#published-preview-2026-11-22-r2) · [Routing and shutdown behavior](../RELIABILITY.md)
