// shows each page's "last updated" time as a date and time in the reader's own timezone. the git-revision-date-localized plugin (type: timeago) writes the commit time as an ISO `datetime` attribute on a `.timeago` span and fills it with relative wording ("3 days ago"); this replaces that wording and drops the class, so the plugin's script, which looks for it every minute, leaves the text alone

const showLocalTimes = () => {
    const format = new Intl.DateTimeFormat(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZoneName: "short",
    });
    for (const span of document.querySelectorAll(".git-revision-date-localized-plugin .timeago")) {
        const when = new Date(span.getAttribute("datetime") || "");
        if (Number.isNaN(when.getTime())) continue;
        span.textContent = format.format(when);
        span.classList.remove("timeago");
    }
};

// the plugin's own script subscribes first, so on a page change this runs after it has written its wording
showLocalTimes();
if (typeof document$ !== "undefined") document$.subscribe(showLocalTimes);
