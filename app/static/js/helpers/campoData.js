// Campo de data em português: dia, mês por extenso e ano.
// O <input type="date"> segue o idioma do browser e, em inglês, mostra mês/dia/ano.
const MESES = [
  "janeiro", "fevereiro", "março", "abril", "maio", "junho",
  "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"
];
const ESTILO = "border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white focus:ring-2 focus:ring-blue-500 focus:outline-none";

// "2026-02-31" tem o formato certo, mas não existe.
export function dataExiste(iso) {
  const [ano, mes, dia] = iso.split("-").map(Number);
  const data = new Date(ano, mes - 1, dia);
  return data.getFullYear() === ano && data.getMonth() === mes - 1 && data.getDate() === dia;
}

// Preenche o contentor e devolve um objeto que se usa como um input:
// value (AAAA-MM-DD, ou "" se estiver incompleto), disabled e addEventListener.
export function criarCampoData(contentor) {
  contentor.classList.add("flex", "gap-2");
  contentor.innerHTML = `
    <input type="text" inputmode="numeric" maxlength="2" placeholder="Dia" aria-label="Dia" autocomplete="off" required class="w-14 ${ESTILO}">
    <select aria-label="Mês" required class="min-w-0 flex-1 ${ESTILO}">
      <option value="">Mês</option>
      ${MESES.map((nome, i) => `<option value="${String(i + 1).padStart(2, "0")}">${nome}</option>`).join("")}
    </select>
    <input type="text" inputmode="numeric" maxlength="4" placeholder="Ano" aria-label="Ano" autocomplete="off" required class="w-16 ${ESTILO}">`;
  const [dia, mes, ano] = contentor.children;

  return {
    get value() {
      const d = dia.value.trim();
      const a = ano.value.trim();
      if (!/^\d{1,2}$/.test(d) || !mes.value || !/^\d{4}$/.test(a)) return "";
      return `${a}-${mes.value}-${d.padStart(2, "0")}`;
    },
    set value(iso) {
      const [a = "", m = "", d = ""] = (iso || "").split("-");
      dia.value = d;
      mes.value = m;
      ano.value = a;
    },
    set disabled(estado) {
      for (const campo of [dia, mes, ano]) campo.disabled = estado;
    },
    addEventListener: (...args) => contentor.addEventListener(...args)
  };
}
