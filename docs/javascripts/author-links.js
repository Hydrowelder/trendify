// shows each author named in a page's footer as their GitHub avatar, linked to their profile, with the name as a tooltip below it. the git-authors plugin writes the names as plain text (its own link is a mailto: to the commit email, which the config turns off), so this replaces the ones listed here and leaves any other name as it is
const AUTHORS = {
    "David Gable": {
        url: "https://github.com/Hydrowelder",
        avatar: "https://github.com/Hydrowelder.png?size=72",
    },
    "Talbot Knighton": {
        url: "https://github.com/TalbotKnighton",
        avatar: "https://github.com/TalbotKnighton.png?size=72",
    },
};

const linkAuthors = () => {
    for (const nav of document.querySelectorAll(".md-source-file nav")) {
        if (nav.querySelector("a") || nav.dataset.authorsLinked) continue;
        const names = (nav.textContent || "").split(",").map((name) => name.trim());
        nav.textContent = "";
        names.forEach((name, i) => {
            const author = AUTHORS[name];
            if (author) {
                const link = document.createElement("a");
                link.className = "author-avatar-link";
                link.href = author.url;
                link.dataset.name = name;
                link.setAttribute("aria-label", name);
                const avatar = document.createElement("img");
                avatar.src = author.avatar;
                avatar.alt = "";
                avatar.loading = "lazy";
                link.append(avatar);
                nav.append(link);
            } else {
                nav.append(name);
                if (i < names.length - 1) nav.append(", ");
            }
        });
        nav.dataset.authorsLinked = "true";
    }
};

linkAuthors();
if (typeof document$ !== "undefined") document$.subscribe(linkAuthors);
