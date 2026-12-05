(() => {
  // Set to the Measurement ID of the inthenose.co GA4 web stream.
  const measurementId = "G-NJYL761909";
  if (location.hostname !== "inthenose.co" || !/^G-[A-Z0-9]+$/.test(measurementId)) return;

  window.dataLayer = window.dataLayer || [];
  function gtag() {
    window.dataLayer.push(arguments);
  }
  window.trackSiteEvent = (name, fields) => gtag("event", name, fields);
  gtag("js", new Date());
  gtag("config", measurementId, {
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
  });

  const script = document.createElement("script");
  script.async = true;
  script.src = "https://www.googletagmanager.com/gtag/js?id=" + measurementId;
  document.head.append(script);

  function trackRetailerClick(event) {
    if (event.type === "auxclick" && event.button !== 1) return;
    const link = event.target.closest?.("a[data-analytics-retailer]");
    if (!link) return;
    const section = link.dataset.analyticsSection ||
      document.querySelector('[data-main-tab][aria-current="page"]')?.dataset.mainTab ||
      (typeof activeMainTab === "string" ? activeMainTab : "fragrance_page");
    window.trackSiteEvent("retailer_click", {
      retailer: link.dataset.analyticsRetailer,
      site_section: section,
      transport_type: "beacon",
    });
  }
  document.addEventListener("click", trackRetailerClick, true);
  document.addEventListener("auxclick", trackRetailerClick, true);
})();
