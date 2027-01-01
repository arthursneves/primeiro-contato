// Quem chega por um link, como /como-foi-feito#ressalvas, já encontra a seção aberta.
function abrirDoEndereco() {
  const secao = document.getElementById(location.hash.slice(1));
  if (secao && secao.tagName === "DETAILS") {
    secao.open = true;
    secao.scrollIntoView();
  }
}
abrirDoEndereco();
window.addEventListener("hashchange", abrirDoEndereco);
