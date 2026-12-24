import { postJSON } from "./helpers/utils.js?v=2";
import { criarCampoData, dataExiste } from "./helpers/campoData.js";
document.addEventListener("DOMContentLoaded", () => {
    let hospedes = [criarHospede()];
    let indiceAtual = 0;
    let gravacaoPendente = Promise.resolve();
    let ultimaListaGuardada;
    let temporizadorGravacao;
    let carregado = false;
    let bloqueado = false;

    function criarHospede() {
        return {
            first_name: "",
            surname: "",
            birth_date: "",
            nationality: "",
            country_of_residence: "",
            city_of_residence: "",
            id_type: "",
            id_number: "",
            country_of_issue: ""
        };
    }

    function obterTokenReserva() {
        const pathSegments = window.location.pathname.split("/").filter(Boolean);
        return pathSegments[pathSegments.length - 1];
    }

    const chaveRascunhoAntigo = `siba_hospedes_draft_${obterTokenReserva()}`;
    try {
        localStorage.removeItem(chaveRascunhoAntigo);
    } catch (error) {
        console.warn("Não foi possível remover um rascunho local antigo.", error);
    }

    async function carregarHospedes() {
        const token = obterTokenReserva();
        const response = await fetch(`/forms/get/${encodeURIComponent(token)}`);

        if (response.status === 404) {
            return [criarHospede()];
        }

        if (!response.ok) {
            const errorBody = await response.text();
            throw new Error(`Erro ao carregar os dados (${response.status}): ${errorBody}`);
        }

        const data = await response.json();
        if (!Array.isArray(data.guests) || data.guests.length === 0) {
            return [criarHospede()];
        }

        return data.guests.map(normalizarHospede);
    }

    function normalizarHospede(hospede) {
        return {
            first_name: hospede.first_name || "",
            surname: hospede.surname || "",
            birth_date: hospede.birth_date || hospede.nascimento || "",
            nationality: hospede.nationality || hospede.nacionalidade || "",
            country_of_residence: hospede.country_of_residence || hospede.paisResidencia || "",
            city_of_residence: hospede.city_of_residence || hospede.cidadeResidencia || "",
            id_type: hospede.id_type || hospede.tipoDocumento || "",
            id_number: hospede.id_number || hospede.documento || "",
            country_of_issue: hospede.country_of_issue || hospede.paisEmissao || ""
        };
    }

    const conteudo = document.getElementById("checkin-conteudo");
    const tabsContainer = document.getElementById("tabs-container");
    const btnSave = document.getElementById("btn-refresh");
    const saveStatus = document.getElementById("checkin-save-status");
    const btnSendSiba = document.getElementById("btn-sendSiba");
    const inputNome = document.getElementById("campo-nome");
    const inputApelido = document.getElementById("campo-apelido");
    const inputNascimento = criarCampoData(document.getElementById("campo-nascimento"));
    const inputNacionalidade = document.getElementById("campo-nacionalidade");
    const inputPaisResidencia = document.getElementById("campo-pais-residencia");
    const inputCidadeResidencia = document.getElementById("campo-cidade-residencia");
    const inputTipoDocumento = document.getElementById("campo-tipo-doc");
    const inputDoc = document.getElementById("campo-doc");
    const inputPaisEmissao = document.getElementById("campo-pais-emissao");
    const btnAdd = document.getElementById("btn-add-hospede");
    const btnRemove = document.getElementById("btn-remove-hospede");
    const btnAnterior = document.getElementById("btn-anterior");
    const btnSeguinte = document.getElementById("btn-seguinte");
    const returnBtn = document.getElementById("btn-back");
    const sibaStatusModal = document.getElementById("siba-status-modal");
    const sibaStatusTitle = document.getElementById("siba-status-title");
    const sibaStatusMessage = document.getElementById("siba-status-message");
    const sibaStatusDetails = document.getElementById("siba-status-details");
    const sibaStatusClose = document.getElementById("siba-status-close");
    const sibaReconcileActions = document.getElementById("siba-reconcile-actions");
    const sibaReconcileAccepted = document.getElementById("siba-reconcile-accepted");
    const sibaReconcileNotReceived = document.getElementById("siba-reconcile-not-received");

    const avisoBloqueio = document.getElementById("aviso-bloqueio");

    // O servidor também recusa estas alterações; aqui evita-se só escrever em vão.
    function definirBloqueio(ativo, entradaComunicada = false) {
        bloqueado = ativo;
        for (const elemento of [
            inputNome, inputApelido, inputNascimento, inputNacionalidade, inputPaisResidencia,
            inputCidadeResidencia, inputTipoDocumento, inputDoc, inputPaisEmissao,
            btnAdd, btnRemove, btnSave
        ]) {
            elemento.disabled = ativo;
        }
        for (const botao of [btnAdd, btnRemove, btnSave]) {
            botao.classList.toggle("opacity-50", ativo);
            botao.classList.toggle("cursor-not-allowed", ativo);
        }
        btnSendSiba.classList.toggle("hidden", entradaComunicada);
        btnSave.classList.toggle("hidden", entradaComunicada);
        avisoBloqueio.textContent = !ativo
            ? ""
            : entradaComunicada
                ? "A entrada já foi comunicada ao SIBA. Os dados só podem ser consultados."
                : "O último envio não tem resultado confirmado. Escolha «Comunicar entrada ao SIBA» para o resolver; não será feito um novo envio sem a sua confirmação.";
    }

    preencherSelect(inputNacionalidade, window.SIBA_NATIONALITIES, "Selecione uma nacionalidade");
    preencherSelect(inputPaisResidencia, window.SIBA_COUNTRIES, "Selecione um país");
    preencherSelect(inputPaisEmissao, window.SIBA_COUNTRIES, "Selecione um país");

    function submitForm() {
        // Gravar antes de carregar substituiria os hóspedes já guardados.
        if (!carregado) {
            return Promise.reject(new Error("Os dados ainda não foram carregados."));
        }
        const token = obterTokenReserva();
        if (bloqueado) {
            return Promise.resolve(token);
        }
        const lista = JSON.stringify(hospedes);
        const gravacao = gravacaoPendente.then(async () => {
            if (lista !== ultimaListaGuardada) {
                await postJSON("/forms/submit/" + encodeURIComponent(token), { guests: JSON.parse(lista) });
                ultimaListaGuardada = lista;
            }
            return token;
        });
        gravacaoPendente = gravacao.catch(() => {});
        return gravacao;
    }

    function guardarAlteracoes() {
        clearTimeout(temporizadorGravacao);
        submitForm().catch((error) => {
            console.error("Erro ao guardar os hóspedes:", error);
            alert("Não foi possível guardar os dados dos hóspedes.");
        });
    }

    function preencherSelect(select, options, placeholder) {
        select.innerHTML = `<option value="">${placeholder}</option>`;
        options.forEach(({ code, name }) => {
            const option = document.createElement("option");
            option.value = code;
            option.textContent = `${name} (${code})`;
            select.appendChild(option);
        });
    }

    function salvarAtual() {
        if (hospedes[indiceAtual]) {
            hospedes[indiceAtual].first_name = inputNome.value;
            hospedes[indiceAtual].surname = inputApelido.value;
            hospedes[indiceAtual].birth_date = inputNascimento.value;
            hospedes[indiceAtual].nationality = inputNacionalidade.value;
            hospedes[indiceAtual].country_of_residence = inputPaisResidencia.value;
            hospedes[indiceAtual].city_of_residence = inputCidadeResidencia.value;
            hospedes[indiceAtual].id_type = inputTipoDocumento.value;
            hospedes[indiceAtual].id_number = inputDoc.value;
            hospedes[indiceAtual].country_of_issue = inputPaisEmissao.value;
        }
    }

    function registarEdicao() {
        saveStatus.textContent = "";
        salvarAtual();
        clearTimeout(temporizadorGravacao);
        temporizadorGravacao = setTimeout(guardarAlteracoes, 700);
    }

    for (const campo of [
        inputNome, inputApelido, inputNascimento, inputNacionalidade, inputPaisResidencia,
        inputCidadeResidencia, inputTipoDocumento, inputDoc, inputPaisEmissao
    ]) {
        campo.addEventListener("input", registarEdicao);
        campo.addEventListener("change", registarEdicao);
    }

    function validarHospedes(mostrarErro = true) {
        const camposObrigatorios = [
            ["surname", "apelido"],
            ["birth_date", "data de nascimento"],
            ["nationality", "nacionalidade"],
            ["country_of_residence", "país de residência"],
            ["city_of_residence", "cidade de residência"],
            ["id_type", "tipo de documento"],
            ["id_number", "número do documento"],
            ["country_of_issue", "país emissor"],
        ];

        for (let index = 0; index < hospedes.length; index += 1) {
            const hospede = hospedes[index];
            const campoEmFalta = camposObrigatorios.find(([campo]) => !String(hospede[campo] || "").trim());

            if (campoEmFalta) {
                if (mostrarErro) {
                    indiceAtual = index;
                    renderizar();
                    alert(`Preencha o campo "${campoEmFalta[1]}" do Hóspede ${index + 1}.`);
                }
                return false;
            }

            // Anterior a hoje, na hora local; o servidor volta a confirmar.
            const agora = new Date();
            const hoje = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate());
            const nascimento = new Date(`${hospede.birth_date}T00:00:00`);
            if (!dataExiste(hospede.birth_date) || nascimento >= hoje || nascimento.getFullYear() < 1900) {
                if (mostrarErro) {
                    indiceAtual = index;
                    renderizar();
                    alert(`A data de nascimento do Hóspede ${index + 1} não é válida. Tem de ser anterior a hoje.`);
                }
                return false;
            }

            // Há documentos só com um nome, mas o mais provável é ser esquecimento.
            if (mostrarErro && !hospede.first_name.trim()) {
                indiceAtual = index;
                renderizar();
                if (!window.confirm(`O Hóspede ${index + 1} não tem nome próprio. O documento só tem mesmo um nome?`)) {
                    return false;
                }
            }
        }

        return true;
    }

    function renderizar() {
        const atual = hospedes[indiceAtual];
        inputNome.value = atual ? atual.first_name || "" : "";
        inputApelido.value = atual ? atual.surname || "" : "";
        inputNascimento.value = atual ? atual.birth_date || atual.nascimento || "" : "";
        inputNacionalidade.value = atual ? atual.nationality || atual.nacionalidade || "" : "";
        inputPaisResidencia.value = atual ? atual.country_of_residence || atual.paisResidencia || "" : "";
        inputCidadeResidencia.value = atual ? atual.city_of_residence || atual.cidadeResidencia || "" : "";
        inputTipoDocumento.value = atual ? atual.id_type || atual.tipoDocumento || "" : "";
        inputDoc.value = atual ? atual.id_number || atual.documento || "" : "";
        inputPaisEmissao.value = atual ? atual.country_of_issue || atual.paisEmissao || "" : "";

        btnAnterior.disabled = indiceAtual === 0;
        btnAnterior.classList.toggle("opacity-50", indiceAtual === 0);
        btnSeguinte.disabled = indiceAtual === hospedes.length - 1;
        btnSeguinte.classList.toggle("opacity-50", indiceAtual === hospedes.length - 1);

        tabsContainer.innerHTML = "";
        hospedes.forEach((_, idx) => {
            const tab = document.createElement("button");
            tab.type = "button";
            tab.textContent = `Hóspede ${idx + 1}`;
            tab.className = `text-xs px-3 py-1 rounded-full font-medium transition-colors ${
                idx === indiceAtual
                    ? "bg-blue-600 text-white"
                    : "bg-slate-200 text-slate-700 hover:bg-slate-300"
            }`;
            tab.addEventListener("click", () => {
                salvarAtual();
                guardarAlteracoes();
                indiceAtual = idx;
                renderizar();
            });
            tabsContainer.appendChild(tab);
        });
    }

    btnRemove.addEventListener("click", () => {
        if (hospedes.length > 1) {
            salvarAtual();
            hospedes.splice(indiceAtual, 1);
            if (indiceAtual >= hospedes.length) {
                indiceAtual = hospedes.length - 1;
            }
            guardarAlteracoes();
            renderizar();
        }
    });

    btnAdd.addEventListener("click", () => {
        salvarAtual();
        guardarAlteracoes();
        hospedes.push(criarHospede());
        indiceAtual = hospedes.length - 1;
        renderizar();
    });

    btnAnterior.addEventListener("click", () => {
        if (indiceAtual > 0) {
            salvarAtual();
            guardarAlteracoes();
            indiceAtual--;
            renderizar();
        }
    });

    btnSeguinte.addEventListener("click", () => {
        if (indiceAtual < hospedes.length - 1) {
            salvarAtual();
            guardarAlteracoes();
            indiceAtual++;
            renderizar();
        }
    });

    
    if (returnBtn) {
        returnBtn.addEventListener("click", () => {
            window.location.href = "/dashboard";
        });
    }

    function atualizarEstadoSiba({
        title,
        message,
        details = "",
        concluido = false,
        sucesso = false,
        reconciliar = false,
    }) {
        sibaStatusTitle.textContent = title;
        sibaStatusMessage.textContent = message;
        sibaStatusDetails.textContent = details;
        sibaStatusDetails.classList.toggle("hidden", !details);
        sibaReconcileActions.classList.toggle("hidden", !reconciliar);
        sibaStatusTitle.className = `text-lg font-bold ${
            sucesso ? "text-emerald-700" : concluido ? "text-red-700" : "text-slate-800"
        }`;
        sibaStatusClose.classList.toggle("hidden", !concluido);
    }

    function abrirEstadoSiba() {
        sibaStatusModal.classList.remove("hidden");
        sibaStatusModal.classList.add("flex");
        atualizarEstadoSiba({
            title: "A aguardar o SIBA",
            message: "O envio está a ser processado. Aguarde, por favor."
        });
    }

    function fecharEstadoSiba() {
        sibaStatusModal.classList.add("hidden");
        sibaStatusModal.classList.remove("flex");
    }

    function mostrarResultadoEnvio(resultado) {
        definirBloqueio(resultado.success, resultado.success);
        if (!resultado.success) {
            atualizarEstadoSiba({
                title: "Envio concluído com erro",
                message: "O SIBA rejeitou os dados enviados.",
                details: [
                    resultado.code ? `Código(s): ${resultado.code}` : "",
                    resultado.description || ""
                ].filter(Boolean).join("\n"),
                concluido: true
            });
            return;
        }

        atualizarEstadoSiba({
            title: "Envio concluído",
            message: "A entrada foi comunicada ao SIBA. Quando os hóspedes saírem, comunique a saída no painel.",
            concluido: true,
            sucesso: true
        });
    }

    async function reconciliarEnvio(decision) {
        if (
            decision === "not_received" &&
            document.body.dataset.sibaEnvironment === "prod" &&
            !window.confirm("Vai autorizar um novo envio para o SIBA de PRODUÇÃO. Confirmar?")
        ) {
            return;
        }

        sibaReconcileAccepted.disabled = true;
        sibaReconcileNotReceived.disabled = true;
        const token = obterTokenReserva();
        try {
            await postJSON(`/forms/resolve/${encodeURIComponent(token)}`, { decision });
            if (decision === "accepted") {
                definirBloqueio(true, true);
                atualizarEstadoSiba({
                    title: "Envio confirmado",
                    message: "Assinalado como recebido no SIBA. Não foi feito um novo envio.",
                    concluido: true,
                    sucesso: true
                });
                return;
            }

            definirBloqueio(false);
            atualizarEstadoSiba({
                title: "A aguardar o SIBA",
                message: "A tentar novamente com um novo número de ficheiro."
            });
            const response = await postJSON(`/forms/get-xml/${encodeURIComponent(token)}`, { kind: "entrada" });
            mostrarResultadoEnvio(await response.json());
        } catch (error) {
            console.error("Erro ao reconciliar o envio para o SIBA:", error);
            const resultadoIncerto = error.message && error.message.includes("(502)");
            if (resultadoIncerto) {
                definirBloqueio(true);
            }
            atualizarEstadoSiba({
                title: "Não foi possível reconciliar o envio",
                message: "Confirme o estado no portal do SIBA antes de voltar a tentar.",
                details: error.message || "Ocorreu um erro inesperado.",
                concluido: true,
                reconciliar: resultadoIncerto
            });
        } finally {
            sibaReconcileAccepted.disabled = false;
            sibaReconcileNotReceived.disabled = false;
        }
    }


    btnSave.addEventListener("click", async () => {
        clearTimeout(temporizadorGravacao);
        saveStatus.textContent = "";
        salvarAtual();

        btnSave.disabled = true;
        saveStatus.textContent = "A guardar…";
        try {
            await submitForm();
            if (saveStatus.textContent) {
                saveStatus.textContent = "Dados guardados.";
            }
        } catch {
            saveStatus.textContent = "Não foi possível guardar os dados.";
        } finally {
            btnSave.disabled = false;
        }
    });

    if (btnSendSiba) {
        btnSendSiba.addEventListener("click", async () => {
            if (
                document.body.dataset.sibaEnvironment === "prod" &&
                !window.confirm("Vai comunicar a entrada ao SIBA de PRODUÇÃO. Confirmar?")
            ) {
                return;
            }
            clearTimeout(temporizadorGravacao);
            salvarAtual();
            if (!validarHospedes()) {
                return;
            }

            abrirEstadoSiba();
            btnSendSiba.disabled = true;
            btnSendSiba.classList.add("opacity-50", "cursor-not-allowed");
            try {
                const token = await submitForm();
                const response = await postJSON("/forms/get-xml/" + encodeURIComponent(token), { kind: "entrada" });
                mostrarResultadoEnvio(await response.json());
            } catch (error) {
                console.error("Erro ao enviar os dados para o SIBA:", error);
                const resultadoIncerto = error.message && error.message.includes("(502)");
                if (resultadoIncerto) {
                    definirBloqueio(true);
                }
                atualizarEstadoSiba({
                    title: "Envio concluído com erro",
                    message: "Não foi possível concluir o envio para o SIBA.",
                    details: error.message || "Ocorreu um erro inesperado.",
                    concluido: true,
                    reconciliar: resultadoIncerto
                });
            } finally {
                btnSendSiba.disabled = false;
                btnSendSiba.classList.remove("opacity-50", "cursor-not-allowed");
            }
        });
    }

    if (sibaStatusClose) {
        sibaStatusClose.addEventListener("click", fecharEstadoSiba);
    }

    sibaReconcileAccepted.addEventListener("click", () => reconciliarEnvio("accepted"));
    sibaReconcileNotReceived.addEventListener("click", () => reconciliarEnvio("not_received"));

    renderizar();
    definirBloqueio(
        document.body.dataset.bloqueado === "true",
        document.body.dataset.entradaComunicada === "true"
    );

    carregarHospedes()
        .then((hospedesCarregados) => {
            hospedes = hospedesCarregados;
            ultimaListaGuardada = JSON.stringify(hospedes);
            renderizar();
            carregado = true;
            conteudo.inert = false;
            conteudo.classList.remove("opacity-50");
        })
        .catch((error) => {
            console.error("Erro ao carregar os dados guardados:", error);
            saveStatus.textContent = "Não foi possível carregar os dados. Recarregue a página antes de editar.";
        });
});
