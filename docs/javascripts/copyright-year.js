// keeps the footer's copyright at the current year, on every page load including instant navigation
document$.subscribe(function () {
    document.querySelectorAll(".copyright-year").forEach(function (element) {
        element.textContent = new Date().getFullYear()
    })
})
