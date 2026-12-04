
let funcionarios = [];
let atualizando = false;

const INTERVALO_ATUALIZACAO = 15000;

const elemento = (id) => document.getElementById(id);

const normalizar = (texto) => String(texto)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();


async function consultarAPI(rota) {
    const resposta = await fetch(rota, {
        cache: "no-store",
        signal: AbortSignal.timeout(10000)
    });

    if (resposta.status === 401) { window.location.replace("/login"); throw new Error("Sessão encerrada"); }
    if (!resposta.ok) {
        throw new Error(`Falha na consulta: ${rota}`);
    }

    return await resposta.json();
}


function atualizarDashboard(dados) {
    elemento("total-funcionarios").textContent =
        dados.total_funcionarios;

    elemento("total-conectados").textContent =
        dados.conectados;

    elemento("total-utilizaram").textContent =
        dados.utilizaram_hoje;

    elemento("total-esgotados").textContent =
        dados.saldo_esgotado;

    elemento("consumo-total").textContent =
        dados.consumo_total;

    elemento("limite-diario").textContent =
        dados.limite_diario;

    elemento("data-atualizacao").textContent =
        `Atualizado em: ${dados.atualizado_em}`;
}


function criarCelula(linha, conteudo) {
    const celula = document.createElement("td");

    celula.textContent = conteudo;
    linha.append(celula);

    return celula;
}


function tabelaVazia(tabela, colunas, mensagem) {
    const linha = document.createElement("tr");
    const celula = criarCelula(linha, mensagem);

    celula.colSpan = colunas;
    celula.className = "tabela-vazia";

    tabela.append(linha);
}


function criarBarra(percentual, classe = "") {
    const barra = document.createElement("div");
    const preenchimento = document.createElement("div");

    barra.className = "barra";

    preenchimento.className =
        `barra-preenchimento ${classe}`;

    preenchimento.style.width =
        `${Math.min(100, Math.max(0, percentual))}%`;

    barra.append(preenchimento);

    return barra;
}


function criarEtiqueta(situacao) {
    const etiqueta = document.createElement("span");

    const situacoes = {
        "Sessao aberta": ["Sessão aberta", "verde"],
        "Disponivel": ["Disponível", "azul"],
        "Esgotado": ["Esgotado", "vermelha"],
        "Nao utilizado": ["Não utilizado", "cinza"],
        "Inativo": ["Inativo", "cinza"]
    };

    const [texto, cor] =
        situacoes[situacao] || [situacao, "cinza"];

    etiqueta.className = `etiqueta etiqueta-${cor}`;
    etiqueta.textContent = texto;

    return etiqueta;
}


function renderizarFuncionarios() {
    const busca = normalizar(elemento("busca").value);
    const setor = elemento("filtro-setor").value;
    const situacao = elemento("filtro-situacao").value;

    const filtrados = funcionarios.filter(f => {
        const correspondeBusca =
            normalizar(f.nome).includes(busca) ||
            normalizar(f.usuario).includes(busca);

        const correspondeSetor =
            !setor || f.setor === setor;

        const correspondeSituacao =
            !situacao || f.situacao === situacao;

        return correspondeBusca &&
            correspondeSetor &&
            correspondeSituacao;
    });

    const tabela = elemento("tabela-funcionarios");

    tabela.replaceChildren();

    elemento("total-resultados").textContent =
        `${filtrados.length} de ${funcionarios.length} funcionários`;

    if (filtrados.length === 0) {
        tabelaVazia(
            tabela,
            8,
            "Nenhum funcionário encontrado."
        );

        return;
    }

    filtrados.forEach(f => {
        const linha = document.createElement("tr");

        criarCelula(linha, f.nome);
        criarCelula(linha, f.usuario);
        criarCelula(linha, f.setor);
        criarCelula(linha, f.utilizado);
        criarCelula(linha, f.saldo);

        const consumo = document.createElement("td");
        consumo.className = "consumo";

        const cor = f.percentual >= 100
            ? "barra-vermelha"
            : "barra-verde";

        const barra = criarBarra(f.percentual, cor);

        const percentual = document.createElement("span");

        percentual.textContent =
            `${f.percentual.toFixed(1)}%`;

        consumo.append(barra, percentual);

        const situacao = document.createElement("td");

        situacao.append(criarEtiqueta(f.situacao));
        if (!f.ativo && f.conectado) situacao.append(document.createTextNode(" — desconexão pendente"));

        linha.append(consumo, situacao);
        const acoes=document.createElement('td');
        for(const [acao,rotulo] of [['editar','Editar'],[f.ativo?'desativar':'reativar',f.ativo?'Desativar':'Reativar'],['redefinir','Senha'],['historico','Auditoria']]){
            const b=document.createElement('button'); b.textContent=rotulo; b.type='button'; b.onclick=()=>abrirGestao(acao,f); acoes.append(b,document.createTextNode(' '));
        }
        if(f.conectado){
            const b=document.createElement('button'); b.type='button'; b.textContent='Desconectar'; b.onclick=()=>desconectarFuncionario(f); acoes.append(b);
        }
        linha.append(acoes);

        tabela.append(linha);
    });
}


function atualizarSetores() {
    const select = elemento("filtro-setor");
    const selecionado = select.value;

    const setores = [...new Set(
        funcionarios.map(f => f.setor)
    )].sort((a, b) => a.localeCompare(b, "pt-BR"));

    select.replaceChildren(
        new Option("Todos os setores", "")
    );

    setores.forEach(setor => {
        select.append(new Option(setor, setor));
    });

    if (setores.includes(selecionado)) {
        select.value = selecionado;
    }
}


function renderizarConectados() {
    const tabela = elemento("tabela-conectados");

    tabela.replaceChildren();

    const conectados = funcionarios.filter(
        f => f.conectado
    );

    if (conectados.length === 0) {
        tabelaVazia(
            tabela,
            4,
            "Nenhum funcionário com sessão aberta."
        );

        return;
    }

    conectados.forEach(f => {
        const linha = document.createElement("tr");

        criarCelula(linha, f.nome);
        criarCelula(linha, f.setor);
        criarCelula(linha, f.utilizado);
        criarCelula(linha, f.saldo);

        tabela.append(linha);
    });
}


function renderizarGrafico() {
    const container = elemento("grafico-utilizacao");

    container.replaceChildren();

    const ativos = funcionarios.filter(f => f.ativo);

    const grupos = [
        {
            nome: "Não utilizaram",
            total: ativos.filter(
                f => f.utilizado_segundos === 0
            ).length,
            cor: "barra-cinza"
        },
        {
            nome: "Utilizaram e possuem saldo",
            total: ativos.filter(
                f => f.utilizado_segundos > 0 &&
                    f.saldo_segundos > 0
            ).length,
            cor: "barra-verde"
        },
        {
            nome: "Saldo esgotado",
            total: ativos.filter(
                f => f.saldo_segundos === 0
            ).length,
            cor: "barra-vermelha"
        }
    ];

    grupos.forEach(grupo => {
        const linha = document.createElement("div");
        linha.className = "grafico-linha";

        const legenda = document.createElement("div");
        legenda.className = "grafico-legenda";

        const nome = document.createElement("span");
        nome.textContent = grupo.nome;

        const quantidade = document.createElement("strong");

        const percentual = ativos.length
            ? grupo.total / ativos.length * 100
            : 0;

        quantidade.textContent =
            `${grupo.total} (${percentual.toFixed(1)}%)`;

        legenda.append(nome, quantidade);

        linha.append(
            legenda,
            criarBarra(percentual, grupo.cor)
        );

        container.append(linha);
    });
}


function atualizarStatus(operacional) {
    elemento("indicador-status").style.background =
        operacional ? "#16a34a" : "#dc2626";

    elemento("status-servidor").textContent =
        operacional
            ? "Painel e banco disponíveis"
            : "Falha na comunicação";
}


async function atualizarPainel() {
    if (atualizando) return;

    atualizando = true;

    try {
        const [dashboard, lista, status] = await Promise.all([
            consultarAPI("/api/dashboard"),
            consultarAPI("/api/funcionarios"),
            consultarAPI("/api/status")
        ]);

        funcionarios = lista;

        atualizarDashboard(dashboard);
        atualizarSetores();
        atualizarFiltrosRelatorio();
        renderizarFuncionarios();
        renderizarConectados();
        renderizarGrafico();

        atualizarStatus(
            status.painel === "Operacional" &&
            status.banco === "Disponivel"
        );

        elemento("aviso-erro").hidden = true;

    } catch (erro) {
        console.error(erro);

        atualizarStatus(false);

        const aviso = elemento("aviso-erro");

        aviso.textContent =
            "Não foi possível atualizar os dados. " +
            "As informações exibidas podem estar desatualizadas.";

        aviso.hidden = false;

    } finally {
        atualizando = false;
    }
}


document.querySelectorAll(".menu[data-pagina]")
    .forEach(botao => {

        botao.addEventListener("click", () => {

            document.querySelectorAll(".menu")
                .forEach(menu => {
                    menu.classList.remove("ativo");
                });

            document.querySelectorAll(".pagina")
                .forEach(pagina => {
                    pagina.hidden = true;
                });

            botao.classList.add("ativo");

            elemento(botao.dataset.pagina).hidden = false;

            elemento("titulo-pagina").textContent =
                botao.textContent.trim();
            if (botao.dataset.pagina === "relatorios" && !elemento("rel-inicio").value) iniciarRelatorio();
        });
    });


elemento("busca").addEventListener(
    "input",
    renderizarFuncionarios
);

elemento("filtro-setor").addEventListener(
    "change",
    renderizarFuncionarios
);

elemento("filtro-situacao").addEventListener(
    "change",
    renderizarFuncionarios
);


atualizarPainel();

setInterval(
    atualizarPainel,
    INTERVALO_ATUALIZACAO
);

let ultimaConsultaRel = null;
function atualizarFiltrosRelatorio() {
    const setor = elemento("rel-setor");
    const anterior = setor.value;
    setor.replaceChildren(new Option("Todos", ""));
    [...new Set(funcionarios.map(f=>f.setor))].sort().forEach(s=>setor.add(new Option(s,s)));
    setor.value = anterior;
    if (setor.selectedIndex < 0) setor.value = "";
    const usuario = elemento("rel-usuario");
    const escolhido = usuario.value;
    usuario.replaceChildren(new Option("Todos", ""));
    funcionarios.filter(f=>!setor.value || f.setor===setor.value).forEach(f=>usuario.add(new Option(f.nome,f.usuario)));
    usuario.value = escolhido;
    if (usuario.selectedIndex < 0) usuario.value = "";
}
function iniciarRelatorio() {
    const hoje = new Intl.DateTimeFormat("sv-SE", {timeZone:"America/Sao_Paulo"}).format(new Date());
    elemento("rel-inicio").value = hoje;
    elemento("rel-fim").value = hoje;
    elemento("rel-inicio").max = hoje;
    elemento("rel-fim").max = hoje;
    consultarRelatorio();
}
function tempoRel(s) {
    return [Math.floor(s/3600),Math.floor(s%3600/60),s%60].map(n=>String(n).padStart(2,"0")).join(":");
}
async function consultarRelatorio() {
    const form = elemento("form-relatorio");
    if (!form.reportValidity()) return;
    const params = new URLSearchParams({inicio:elemento("rel-inicio").value,fim:elemento("rel-fim").value,setor:elemento("rel-setor").value,usuario:elemento("rel-usuario").value});
    const botao = form.querySelector('[type="submit"]');
    if (botao.disabled) return;
    botao.disabled = true;
    elemento("rel-exportar").disabled = true;
    elemento("rel-resultado").hidden = true;
    elemento("rel-mensagem").textContent = "Consultando...";
    try {
        const d = await consultarAPI("/api/relatorios?"+params);
        elemento("rel-total").textContent = d.funcionarios;
        elemento("rel-sessoes").textContent = d.sessoes;
        elemento("rel-consumo").textContent = d.consumo;
        elemento("rel-limites").textContent = d.limites;
        const tabela = elemento("rel-tabela");
        tabela.replaceChildren();
        d.linhas.forEach(f=>{const tr=document.createElement("tr"); [f.nome,f.usuario,f.setor,f.sessoes,f.consumo,f.limites].forEach(v=>criarCelula(tr,v)); tabela.append(tr);});
        if (!d.linhas.length) tabelaVazia(tabela,6,"Nenhum funcionário encontrado.");
        const grafico=elemento("rel-grafico"); grafico.replaceChildren();
        const max=Math.max(1,...d.diario.map(x=>x.segundos));
        d.diario.forEach(x=>{const linha=document.createElement("div"); linha.className="grafico-linha"; const legenda=document.createElement("div"); legenda.className="grafico-legenda"; const nome=document.createElement("span"); nome.textContent=x.data.split("-").reverse().join("/"); const valor=document.createElement("strong"); valor.textContent=tempoRel(x.segundos); legenda.append(nome,valor); linha.append(legenda,criarBarra(x.segundos/max*100)); grafico.append(linha);});
        ultimaConsultaRel=params.toString();
        elemento("rel-mensagem").textContent=`Resultado: ${d.inicio} a ${d.fim}. Exportação recalcula os dados no momento do download.`;
        elemento("rel-resultado").hidden=false;
        elemento("rel-exportar").disabled=false;
    } catch(e) { elemento("rel-mensagem").textContent="Falha na consulta. Verifique as datas (até 366 dias, sem datas futuras) e o servidor."; }
    finally { botao.disabled=false; }
}
elemento("form-relatorio").addEventListener("submit", e=>{e.preventDefault(); consultarRelatorio();});
elemento("rel-setor").addEventListener("change", atualizarFiltrosRelatorio);
elemento("rel-exportar").addEventListener("click", ()=>{if(ultimaConsultaRel) window.location.href="/api/relatorios/excel?"+ultimaConsultaRel;});


let infraOcupada = false;
async function atualizarInfraestrutura() {
    if (infraOcupada || elemento("infraestrutura").hidden) return;
    infraOcupada = true;
    try {
        const dados = await consultarAPI("/api/infraestrutura");
        const tabela = elemento("infra-tabela");
        const recursos = elemento("infra-recursos");
        tabela.replaceChildren(); recursos.replaceChildren();
        for (const c of dados.componentes) {
            if (["CPU", "RAM", "Disco", "Uptime"].includes(c.nome)) {
                const card = document.createElement("article"); card.className = "card infra-card";
                const nome = document.createElement("span"); nome.textContent = c.nome;
                const valor = document.createElement("strong");
                const pct = c.recente && c.detalhe.match(/^(\d+(?:\.\d+)?)%/);
                valor.textContent = !c.recente ? "--" : pct ? pct[0] : c.nome === "Uptime" ? c.detalhe : c.estado;
                const detalhe = document.createElement("small"); detalhe.textContent = c.estado + " · " + c.detalhe;
                card.append(nome, valor);
                if (pct) card.append(criarBarra(Number(pct[1]), Number(pct[1]) >= 95 ? "barra-vermelha" : ""));
                card.append(detalhe); recursos.append(card);
            } else {
                const linha = document.createElement("tr"); criarCelula(linha,c.nome);
                const estado = criarCelula(linha, "");
                const etiqueta = document.createElement("span");
                etiqueta.className = "etiqueta etiqueta-" + (c.estado === "Operacional" ? "verde" : c.estado === "Indisponivel" ? "vermelha" : "cinza");
                etiqueta.textContent = c.estado; estado.append(etiqueta);
                criarCelula(linha,c.detalhe); criarCelula(linha,c.atualizado || "--"); tabela.append(linha);
            }
        }
        elemento("infra-atualizacao").textContent = dados.componentes.every(c=>c.recente) ? "Dados recentes do supervisor" : "Atenção: dados ausentes ou desatualizados";
    } catch (e) {
        elemento("infra-recursos").replaceChildren(); elemento("infra-tabela").replaceChildren();
        elemento("infra-atualizacao").textContent = "Falha ao consultar infraestrutura";
    } finally { infraOcupada = false; }
}
document.querySelector('[data-pagina="infraestrutura"]').addEventListener("click", atualizarInfraestrutura);
setInterval(atualizarInfraestrutura, 15000);
elemento("infra-log-atualizar").addEventListener("click", async () => {
    const botao = elemento("infra-log-atualizar"); botao.disabled = true;
    try {
        const servico = elemento("infra-log-servico").value;
        const dados = await consultarAPI("/api/infraestrutura/logs?servico=" + encodeURIComponent(servico));
        elemento("infra-log").textContent = dados.linhas.join("\n") || "Arquivo vazio.";
    } catch (e) { elemento("infra-log").textContent = "Não foi possível consultar o log."; }
    finally { botao.disabled = false; }
});

let dadosAlertas = null;
let alertasOcupado = false;
const camposAlertas = ['componente','situacao','gravidade','inicio','fim'];
function filtrosAlertas() {
    return Object.fromEntries(camposAlertas.map(k=>[k,elemento('alert-'+k).value]));
}
function renderizarAlertas() {
    const tabela=elemento('alert-tabela'); tabela.replaceChildren();
    const exportar=elemento('alert-exportar'); exportar.disabled=true;
    if (!dadosAlertas) return;
    const f=filtrosAlertas();
    if (f.inicio && f.fim && f.inicio>f.fim) {
        elemento('alert-resultado').textContent='Período inválido.'; return;
    }
    const itens=dadosAlertas.incidentes.filter(i=>{
        const dia=i.inicio_texto.slice(0,10).split('/').reverse().join('-');
        return (!f.inicio||dia>=f.inicio)&&(!f.fim||dia<=f.fim)&&['componente','situacao','gravidade'].every(k=>!f[k]||f[k]===i[k]);
    });
    for (const i of itens) {
        const tr=document.createElement('tr'); criarCelula(tr,i.componente);
        for (const [valor,cor] of [[i.gravidade==='Critico'?'Crítico':'Atenção',i.gravidade==='Critico'?'vermelha':'cinza'],[i.situacao,i.situacao==='Ativo'?'vermelha':'verde']]) {
            const td=criarCelula(tr,''); const tag=document.createElement('span'); tag.className='etiqueta etiqueta-'+cor; tag.textContent=valor; td.append(tag);
        }
        criarCelula(tr,i.inicio_texto); criarCelula(tr,i.fim_texto||'--'); criarCelula(tr,i.duracao);
        criarCelula(tr,[i.motivo,i.ultimo_detalhe!==i.motivo?i.ultimo_detalhe:null,i.recuperacao?'Recuperação: '+i.recuperacao:null].filter(Boolean).join(' | '));
        const td=criarCelula(tr,i.reconhecido || '');
        if (!i.reconhecido) {
            const b=document.createElement('button'); b.className='acao-rel'; b.textContent='Reconhecer';
            b.onclick=async()=>{ if(!confirm('Reconhecer este incidente?')) return; b.disabled=true; try { const r=await fetch('/api/alertas/'+i.id+'/reconhecer',{method:'POST',headers:{'X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content}}); if(r.status===401){location.replace('/login');return;} if(!r.ok)throw Error(); await atualizarAlertas(); }catch(e){alert('Falha ao reconhecer incidente.');}finally{b.disabled=false;} }; td.append(b);
        } tabela.append(tr);
    }
    if (!itens.length) tabelaVazia(tabela,8,'Nenhum incidente encontrado.');
    elemento('alert-resultado').textContent=`${itens.length} incidente(s). Exportação recalcula os dados no momento do download.`;
    exportar.disabled=false;
}
async function atualizarAlertas() {
    if (alertasOcupado||elemento('alertas').hidden) return;
    alertasOcupado=true;
    try {
        dadosAlertas=await consultarAPI('/api/alertas');
        const d=dadosAlertas;
        for (const [id,k] of [['ativos','ativos'],['criticos','criticos_ativos'],['resolvidos','resolvidos'],['eventos','eventos_registrados']]) elemento('alert-'+id).textContent=(!d.supervisor_recente&&['ativos','criticos'].includes(id))?'--':d[k];
        elemento('alert-status').textContent=d.supervisor_recente?'Dados recentes do supervisor':'Atenção: supervisor desatualizado; histórico pode estar incompleto.';
        const sel=elemento('alert-componente'); const anterior=sel.value;
        sel.replaceChildren(new Option('Todos',''));
        for (const nome of [...new Set(d.incidentes.map(i=>i.componente))].sort()) sel.add(new Option(nome,nome));
        sel.value=anterior; if(sel.selectedIndex<0) sel.selectedIndex=0;
        renderizarAlertas();
    } catch(e) {
        dadosAlertas=null;
        for(const id of ['ativos','criticos','resolvidos','eventos']) elemento('alert-'+id).textContent='--';
        elemento('alert-status').textContent='Falha ao consultar alertas.';
        elemento('alert-resultado').textContent=''; renderizarAlertas();
    } finally { alertasOcupado=false; }
}
for(const k of camposAlertas) elemento('alert-'+k).addEventListener('change',renderizarAlertas);
elemento('alert-exportar').addEventListener('click',()=>{window.location.href='/api/alertas/excel?'+new URLSearchParams(filtrosAlertas());});
document.querySelector('[data-pagina="alertas"]').addEventListener('click',atualizarAlertas);
setInterval(atualizarAlertas,15000);

let gestaoAtual=null;
async function abrirGestao(acao,f={}){
 const dlg=elemento('gestao-dialog'), campos=elemento('gestao-campos'); campos.replaceChildren(); elemento('gestao-aviso').textContent='';
 if(acao==='historico'){try{const h=await consultarAPI('/api/gestao/'+encodeURIComponent(f.usuario)+'/historico'); alert(h.map(x=>x.data+' | '+x.acao+' | '+x.resultado).join('\n')||'Sem alterações registradas');}catch(e){alert('Falha ao consultar auditoria');}return;}
 gestaoAtual={acao,usuario:f.usuario||''}; elemento('gestao-titulo').textContent=acao+' '+(f.nome||'funcionário');
 function campo(nome,label,valor='',tipo='text'){const l=document.createElement('label');l.textContent=label; l.style.display='block';const i=document.createElement('input');i.name=nome;i.type=tipo;i.value=valor;i.required=true;i.autocomplete='off';i.style.cssText='display:block;width:100%;margin:6px 0 12px;padding:8px;box-sizing:border-box';l.append(i);campos.append(l);}
 if(acao==='cadastrar'){campo('matricula','Matrícula');campo('usuario','Usuário');}
 if(['cadastrar','editar'].includes(acao)){campo('nome','Nome',f.nome);campo('setor','Setor',f.setor);}
 if(['cadastrar','redefinir'].includes(acao)){campo('senha','Nova senha (8 a 64 caracteres)','','password');campo('confirmacao','Confirmar senha','','password');}
 if(acao==='cadastrar'||acao==='reativar'){elemento('gestao-aviso').textContent='Alteração sem reiniciar o FreeRADIUS.';}
 if(acao==='redefinir'){elemento('gestao-aviso').textContent='A nova senha vale para novas autenticações completas. Sessões existentes e cache do AP não são invalidados automaticamente.';}
 if(acao==='desativar'){elemento('gestao-aviso').textContent='Bloqueia novas autenticações completas e solicita a fiscalização das conexões pelo monitor. A desconexão pode ficar pendente se um AP estiver indisponível.';}
 dlg.showModal();
}
elemento('novo-func').onclick=()=>abrirGestao('cadastrar');
elemento('gestao-cancelar').onclick=()=>elemento('gestao-dialog').close();
elemento('gestao-dialog').addEventListener('close',()=>elemento('gestao-campos').replaceChildren());
elemento('gestao-form').onsubmit=async e=>{e.preventDefault();const form=e.currentTarget;const d={...gestaoAtual,...Object.fromEntries(new FormData(form))};if(d.senha!==d.confirmacao){alert('Senhas diferentes');return;}delete d.confirmacao;if(d.acao!=='editar'&&!confirm('Confirma a alteração de acesso?'))return;d.confirmar=true;const b=form.querySelector('[type=submit]');b.disabled=true;try{const r=await fetch('/api/gestao',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},body:JSON.stringify(d)});if(r.status===401){location.replace('/login');return;}const j=await r.json();if(!r.ok)throw Error(j.erro);elemento('gestao-dialog').close();await atualizarPainel();alert(j.mensagem || 'Alteração concluída');}catch(e){alert(e.message||'Resultado incerto; verifique antes de repetir');}finally{b.disabled=false;}};

let desconexaoEmCurso=false;
async function desconectarFuncionario(f){
 if(desconexaoEmCurso || !confirm('Desconectar '+f.nome+'? O dispositivo poderá reconectar se tiver saldo.'))return;
 desconexaoEmCurso=true;
 try{
  const r=await fetch('/api/sessoes/desconectar',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},body:JSON.stringify({usuario:f.usuario,confirmar:true})});
  if(r.status===401){location.replace('/login');return;}
  const j=await r.json(); if(!r.ok)throw Error(j.erro); alert(j.mensagem); await atualizarPainel();
 }catch(e){alert(e.message||'Resultado incerto; confira antes de repetir');}finally{desconexaoEmCurso=false;}
}

async function carregarConfiguracoes(){
    try {
        const d=await consultarAPI('/api/configuracoes');
        elemento('cfg-limite').textContent=d.limite;
        const t=elemento('cfg-auditoria');t.replaceChildren();
        for(const a of d.auditoria){const tr=document.createElement('tr');for(const v of [a.instante,a.usuario,a.acao,a.resultado]){const td=document.createElement('td');td.textContent=v;tr.append(td);}t.append(tr);}
        elemento('cfg-status').textContent=d.auditoria.length+' registros';
    }catch(e){elemento('cfg-status').textContent='Falha na consulta';}
}
async function postarConfiguracao(rota,d){
    const r=await fetch(rota,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},body:JSON.stringify(d)});
    if(r.status===401){location.replace('/login');throw Error('Entre novamente');}
    const j=await r.json();if(!r.ok)throw Error(j.erro);return j;
}
document.querySelector('[data-pagina="configuracoes"]').addEventListener('click',carregarConfiguracoes);
elemento('cfg-atualizar').onclick=carregarConfiguracoes;
elemento('cfg-backup').onclick=async()=>{const b=elemento('cfg-backup');b.disabled=true;try{const j=await postarConfiguracao('/api/configuracoes/backup',{});elemento('cfg-backup-status').textContent='Backup concluído: '+j.arquivo;await carregarConfiguracoes();}catch(e){elemento('cfg-backup-status').textContent=e.message;}finally{b.disabled=false;}};
elemento('cfg-senha').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const d=Object.fromEntries(new FormData(f));if(d.nova!==d.confirmacao){alert('Senhas diferentes');return;}if(!confirm('Alterar senha e encerrar sessões administrativas?'))return;const b=f.querySelector('button');b.disabled=true;try{await postarConfiguracao('/api/configuracoes/senha',d);f.reset();location.replace('/login');}catch(e){alert(e.message);}finally{b.disabled=false;}};
