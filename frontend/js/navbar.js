const link = [
    {text: "Harta",       href: "index.html"},
    {text: "Statistici",  href: "statistici.html"},
    {text: "Admin",       href: "mod.html"},
    {text: "Login",       href: "login.html"}
]

function constructNavbar() {
    const navbar = document.getElementById("nav");

    if (!navbar) return;

    const currentPage = window.location.pathname.split("/").pop();

    let html = `<a class="logo" href="index.html">BearWare</a><ul>`;
    for (const l of link) {
        const active = currentPage === l.href ? "activ" : "";
        html += `<li><a href="${l.href}" class="${active}">${l.text}</a></li>`;
    }
    html += "</ul>";

    navbar.innerHTML = html;
}

constructNavbar();