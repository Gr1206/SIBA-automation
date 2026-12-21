// O FastAPI devolve {"detail": "texto"} ou, na validação, {"detail": [{msg}]}.
export function lerDetalheErro(corpo) {
  try {
    const { detail } = JSON.parse(corpo);
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((erro) => erro.msg).join("; ");
  } catch {
    // O corpo não é JSON: mostra-se tal como veio.
  }
  return corpo;
}

export async function postJSON(endpoint, payload) {
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });

  if (!response.ok) {
    const errorBody = await response.text();
    throw new Error(`Erro ao enviar os dados (${response.status}): ${lerDetalheErro(errorBody)}`);
  }

  return response;
}