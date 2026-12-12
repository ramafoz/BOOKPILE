import { type FormEvent, useState } from "react";
import AdminSecurityIpReveal from "./AdminSecurityIpReveal";
import { useLocale } from "./LocaleContext";
import { type AppLocale, formatLocalDateTime } from "./locale";
import { type AdminSecurityCase, serverApi } from "./serverApi";

type Labels = [string, string, string, string, string, string, string, string, string, string, string,
  string, string, string, string, string, string, string, string, string];

const copy: Record<AppLocale, Labels> = {
  en: ["Security incidents", "Open", "Closed", "From (local time)", "Until (local time)", "Open incident", "Close incident", "Review events", "Refresh", "No incidents", "No events", "Showing the 20 most recent incidents", "Health request", "Scanner probe", "Observed", "Client correlation", "Revision", "Event time", "Use a past interval of up to 15 minutes.", "Rejected admin passkey checks"],
  es: ["Incidentes de seguridad", "Abiertos", "Cerrados", "Desde (hora local)", "Hasta (hora local)", "Abrir incidente", "Cerrar incidente", "Revisar eventos", "Actualizar", "Sin incidentes", "Sin eventos", "Se muestran los 20 incidentes más recientes", "Petición de salud", "Sondeo de escáner", "Observado", "Correlación del cliente", "Revisión", "Hora del evento", "Usa un intervalo pasado de hasta 15 minutos.", "Verificaciones adicionales rechazadas"],
  gl: ["Incidentes de seguridade", "Abertos", "Pechados", "Desde (hora local)", "Ata (hora local)", "Abrir incidente", "Pechar incidente", "Revisar eventos", "Actualizar", "Sen incidentes", "Sen eventos", "Amósanse os 20 incidentes máis recentes", "Petición de saúde", "Sondaxe de escáner", "Observado", "Correlación do cliente", "Revisión", "Hora do evento", "Usa un intervalo pasado de ata 15 minutos.", "Verificacións adicionais rexeitadas"],
  pt: ["Incidentes de segurança", "Abertos", "Fechados", "Desde (hora local)", "Até (hora local)", "Abrir incidente", "Fechar incidente", "Rever eventos", "Atualizar", "Sem incidentes", "Sem eventos", "São apresentados os 20 incidentes mais recentes", "Pedido de estado", "Sondagem de scanner", "Observado", "Correlação do cliente", "Revisão", "Hora do evento", "Use um intervalo passado de até 15 minutos.", "Verificações adicionais rejeitadas"],
  ca: ["Incidents de seguretat", "Oberts", "Tancats", "Des de (hora local)", "Fins a (hora local)", "Obre l’incident", "Tanca l’incident", "Revisa els esdeveniments", "Actualitza", "Cap incident", "Cap esdeveniment", "Es mostren els 20 incidents més recents", "Petició d’estat", "Sondeig d’escàner", "Observat", "Correlació del client", "Revisió", "Hora de l’esdeveniment", "Fes servir un interval passat de fins a 15 minuts.", "Verificacions addicionals rebutjades"],
  it: ["Incidenti di sicurezza", "Aperti", "Chiusi", "Da (ora locale)", "A (ora locale)", "Apri incidente", "Chiudi incidente", "Esamina eventi", "Aggiorna", "Nessun incidente", "Nessun evento", "Sono mostrati i 20 incidenti più recenti", "Richiesta di stato", "Sonda dello scanner", "Osservato", "Correlazione client", "Revisione", "Ora dell’evento", "Usa un intervallo passato di massimo 15 minuti.", "Vérifications supplémentaires rejetées"],
  fr: ["Incidents de sécurité", "Ouverts", "Fermés", "Du (heure locale)", "Au (heure locale)", "Ouvrir un incident", "Fermer l’incident", "Consulter les événements", "Actualiser", "Aucun incident", "Aucun événement", "Les 20 incidents les plus récents sont affichés", "Requête de santé", "Sonde de scanner", "Observé", "Corrélation du client", "Révision", "Heure de l’événement", "Choisissez une période passée de 15 minutes maximum.", "Verifiche aggiuntive rifiutate"],
  eu: ["Segurtasun-gorabeherak", "Irekiak", "Itxiak", "Hasiera (tokiko ordua)", "Amaiera (tokiko ordua)", "Ireki gorabehera", "Itxi gorabehera", "Berrikusi gertaerak", "Eguneratu", "Ez dago gorabeherarik", "Ez dago gertaerarik", "Azken 20 gorabeherak erakusten dira", "Osasun-eskaera", "Eskaner-zunda", "Behatua", "Bezeroaren korrelazioa", "Berrikuspena", "Gertaeraren ordua", "Aukeratu iraganeko tarte bat, gehienez 15 minutukoa.", "Baztertutako egiaztapen gehigarriak"],
  oc: ["Incidents de seguretat", "Dubèrts", "Barrats", "De (ora locau)", "A (ora locau)", "Daurir incident", "Barrar incident", "Revisar es eveniments", "Actualizar", "Cap incident", "Cap eveniment", "Se mòstren es 20 incidents mès recents", "Demanda de salut", "Sonda d’escanèr", "Observat", "Correlacion deth client", "Revision", "Ora der eveniment", "Triga un interval passat de maxim 15 menutes.", "Verificacions addicionaus refusades"],
  zh: ["安全事件调查", "进行中", "已关闭", "开始（本地时间）", "结束（本地时间）", "开启调查", "关闭调查", "查看事件", "刷新", "没有调查", "没有事件", "显示最近 20 项调查", "健康检查请求", "扫描探测", "已观测", "客户端关联码", "修订版本", "事件时间", "请选择过去不超过 15 分钟的时段。", "管理员通行密钥二次验证被拒"],
};

type Props = {
  busy: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
  verifyWithKey?: () => Promise<void>;
};

export default function AdminSecurityCases({ busy, run, verifyWithKey }: Props) {
  const { locale } = useLocale();
  const [title, open, closed, from, until, create, close, review, refresh, noCases, noEvents,
    truncated, health, scanner, observed, correlation, revision, eventTime, interval, rejectedLabel] = copy[locale];
  const [status, setStatus] = useState<"open" | "closed">("open");
  const [result, setResult] = useState<Awaited<ReturnType<typeof serverApi.adminSecurityCases>> | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [report, setReport] = useState<Awaited<ReturnType<typeof serverApi.adminSecurityCaseEvents>> | null>(null);
  const events = report?.events;
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [invalid, setInvalid] = useState(false);
  const [revealTarget, setRevealTarget] = useState<string | null>(null);

  async function load(next: "open" | "closed") {
    setSelected(null);
    setReport(null);
    setRevealTarget(null);
    setResult(null);
    setStatus(next);
    setResult(await serverApi.adminSecurityCases(next));
  }

  function openCase(event: FormEvent) {
    event.preventDefault();
    const first = new Date(start);
    const last = new Date(end);
    if (!(last.getTime() > first.getTime() && last.getTime() <= Date.now()
      && last.getTime() - first.getTime() <= 15 * 60_000
      && first.getTime() > Date.now() - 14 * 24 * 60 * 60_000)) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    void run(async () => {
      await serverApi.openAdminSecurityCase(first.toISOString(), last.toISOString());
      await load("open");
    });
  }

  function showEvents(item: AdminSecurityCase) {
    setReport(null);
    setRevealTarget(null);
    setSelected(item.id);
    void run(async () => setReport(await serverApi.adminSecurityCaseEvents(item.id)));
  }

  const [viewCases, caseStatus, ipUnavailable] = sectionCopy[locale];

  return <section className="server-admin-accounts" aria-labelledby="admin-security-cases-heading">
    <h3 id="admin-security-cases-heading">{title}</h3>
    <details className="server-admin-disclosure" onToggle={(event) => {
      if (!event.currentTarget.open) setRevealTarget(null);
    }}>
      <summary>{viewCases}</summary>
      <div className="server-admin-disclosure-content">
        <form className="server-form" onSubmit={openCase}>
          <label className="server-field">{from}
            <input type="datetime-local" step="0.001" value={start}
              onChange={(event) => setStart(event.target.value)} required disabled={busy} />
          </label>
          <label className="server-field">{until}
            <input type="datetime-local" step="0.001" value={end}
              onChange={(event) => setEnd(event.target.value)} required disabled={busy} />
          </label>
          {invalid && <p role="alert">{interval}</p>}
          <button type="submit" disabled={busy}>{create}</button>
        </form>
        <div className="server-form">
          <label className="server-field">{caseStatus}
            <select value={status} disabled={busy} onChange={(event) => {
              const next = event.target.value === "closed" ? "closed" : "open";
              void run(() => load(next));
            }}><option value="open">{open}</option><option value="closed">{closed}</option></select>
          </label>
          <button type="button" disabled={busy} onClick={() => void run(() => load(status))}>{refresh}</button>
        </div>
        {result && result.cases.length === 0 && <p role="status">{noCases}</p>}
        {result?.truncated && <p role="status">{truncated}</p>}
        {result?.cases.map((item) => <section className="server-admin-incident" key={item.id}>
          <h4>{item.reference}</h4>
          <p>{formatLocalDateTime(item.window_start, locale)} – {formatLocalDateTime(item.window_end, locale)}</p>
          {!item.closed_at && <div className="server-admin-account-pages">
            <button type="button" disabled={busy} onClick={() => showEvents(item)}>{review}</button>
            <button type="button" disabled={busy} onClick={() => void run(async () => {
              await serverApi.closeAdminSecurityCase(item.id);
              await load("open");
            })}>{close}</button>
          </div>}
          {selected === item.id && report && <p role="status">{rejectedLabel} · {report.admin_step_up_rejected}</p>}
          {selected === item.id && events && (events.length === 0 ? (
            report?.admin_step_up_rejected === 0 && <p role="status">{noEvents}</p>
          ) : <>
            {!verifyWithKey && <p role="status">{ipUnavailable}</p>}
            <ul className="server-admin-incident-events">{events.map((event) => <li key={event.event_id}>
              <strong>{event.event_class === "scanner_probe" ? scanner : health} · {observed}</strong>
              <dl className="server-admin-account-facts">
                <div><dt>{eventTime}</dt><dd>{formatLocalDateTime(event.occurred_at, locale)}</dd></div>
                <div><dt>{correlation}</dt><dd>{event.client_correlation}</dd></div>
                <div><dt>{revision}</dt><dd>{event.deployment_revision}</dd></div>
              </dl>
              {verifyWithKey && <div>
                <button type="button" disabled={busy} aria-expanded={revealTarget === event.event_id}
                  onClick={() => setRevealTarget(revealTarget === event.event_id ? null : event.event_id)}>
                  {ipActions[locale]}
                </button>
                {revealTarget === event.event_id && <AdminSecurityIpReveal caseId={item.id} eventId={event.event_id}
                  busy={busy} run={run} verifyWithKey={verifyWithKey} />}
              </div>}
            </li>)}</ul>
          </>)}
        </section>)}
      </div>
    </details>
  </section>;
}

const sectionCopy: Record<AppLocale, [open: string, status: string, ipUnavailable: string]> = {
  en: ["View incidents", "Incident status", "IP reveal is unavailable in this session."],
  gl: ["Ver incidentes", "Estado do incidente", "A consulta da IP non está dispoñible nesta sesión."],
  es: ["Ver incidentes", "Estado del incidente", "La consulta de IP no está disponible en esta sesión."],
  pt: ["Ver incidentes", "Estado do incidente", "A consulta de IP não está disponível nesta sessão."],
  ca: ["Mostra els incidents", "Estat de l’incident", "La consulta de la IP no està disponible en aquesta sessió."],
  it: ["Visualizza gli incidenti", "Stato dell’incidente", "La visualizzazione dell’IP non è disponibile in questa sessione."],
  fr: ["Voir les incidents", "État de l’incident", "La consultation de l’IP est indisponible dans cette session."],
  eu: ["Ikusi gorabeherak", "Gorabeheraren egoera", "IPa kontsultatzea ez dago erabilgarri saio honetan."],
  oc: ["Veir es incidents", "Estat der incident", "Era consulta dera IP non ei disponibla en aguesta session."],
  zh: ["查看调查", "调查状态", "此会话无法查看 IP。"],
};

const ipActions: Record<AppLocale, string> = {
  en: "Reveal client IP", es: "Mostrar IP del cliente", gl: "Amosar o IP do cliente",
  pt: "Mostrar IP do cliente", ca: "Mostra la IP del client", it: "Mostra l’IP del client",
  fr: "Afficher l’IP du client", eu: "Erakutsi bezeroaren IPa", oc: "Mostrar era IP deth client",
  zh: "显示客户端 IP",
};
