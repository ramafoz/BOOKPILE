import { type ReactNode, useEffect, useRef, useState } from "react";
import { useLocale } from "./LocaleContext";
import { type AppLocale, formatLocalDateTime, intlLocale } from "./locale";
import { type AdminHealth, serverApi } from "./serverApi";

type Copy = {
  title: string; open: string; refresh: string; close: string;
  sections: [string, string, string, string, string];
  statuses: [string, string, string, string];
  dependencies: [string, string];
  emailCounts: [string, string];
  deepCounts: [string, string, string, string, string];
  d5Counts: [string, string, string, string, string];
  readiness: [string, string, string];
  backupAge: string;
};

const copy: Record<AppLocale, Copy> = {
  en: {
    title: "Operational health", open: "View operational health", refresh: "Refresh results", close: "Close results",
    sections: ["Service availability", "Backup freshness", "Email queue", "Deep reconciliation", "D5 indicators · 15 minutes"],
    statuses: ["Healthy", "Needs attention", "No data", "Out of date"],
    dependencies: ["Database", "Private objects"], emailCounts: ["Failed", "Overdue"],
    deepCounts: ["Expected", "Stored", "Missing", "Orphaned", "Mismatched"],
    d5Counts: ["Lease conflicts", "Scanner probes", "Temporary bans", "Repeated validation failures", "Rejected admin passkey checks"],
    readiness: ["Readiness failures (503)", "Both dependencies", "Unknown dependency"], backupAge: "Backup age at check",
  },
  es: {
    title: "Estado operativo", open: "Ver estado operativo", refresh: "Actualizar resultados", close: "Cerrar resultados",
    sections: ["Disponibilidad del servicio", "Vigencia de las copias", "Cola de correo", "Reconciliación profunda", "Indicadores D5 · 15 minutos"],
    statuses: ["Correcto", "Requiere atención", "Sin datos", "Datos caducados"],
    dependencies: ["Base de datos", "Objetos privados"], emailCounts: ["Fallidos", "Atrasados"],
    deepCounts: ["Esperados", "Almacenados", "Ausentes", "Huérfanos", "No coincidentes"],
    d5Counts: ["Conflictos de exclusión", "Sondeos de escáneres", "Bloqueos temporales", "Fallos repetidos de validación", "Verificaciones adicionales rechazadas"],
    readiness: ["Fallos de disponibilidad (503)", "Ambas dependencias", "Dependencia desconocida"], backupAge: "Antigüedad de la copia al comprobar",
  },
  gl: {
    title: "Estado operativo", open: "Ver estado operativo", refresh: "Actualizar resultados", close: "Pechar resultados",
    sections: ["Dispoñibilidade do servizo", "Vixencia das copias", "Cola de correo", "Reconciliación profunda", "Indicadores D5 · 15 minutos"],
    statuses: ["Correcto", "Require atención", "Sen datos", "Datos caducados"],
    dependencies: ["Base de datos", "Obxectos privados"], emailCounts: ["Con erros", "Atrasados"],
    deepCounts: ["Esperados", "Almacenados", "Ausentes", "Orfos", "Non coincidentes"],
    d5Counts: ["Conflitos de exclusión", "Sondaxes de escáneres", "Bloqueos temporais", "Erros repetidos de validación", "Verificacións adicionais rexeitadas"],
    readiness: ["Erros de dispoñibilidade (503)", "Ambas as dependencias", "Dependencia descoñecida"], backupAge: "Antigüidade da copia ao comprobar",
  },
  pt: {
    title: "Estado operacional", open: "Ver estado operacional", refresh: "Atualizar resultados", close: "Fechar resultados",
    sections: ["Disponibilidade do serviço", "Atualidade das cópias", "Fila de correio", "Reconciliação profunda", "Indicadores D5 · 15 minutos"],
    statuses: ["Normal", "Requer atenção", "Sem dados", "Dados desatualizados"],
    dependencies: ["Base de dados", "Objetos privados"], emailCounts: ["Com falha", "Em atraso"],
    deepCounts: ["Esperados", "Armazenados", "Em falta", "Órfãos", "Divergentes"],
    d5Counts: ["Conflitos de exclusão", "Sondagens de scanners", "Bloqueios temporários", "Falhas repetidas de validação", "Verificações adicionais rejeitadas"],
    readiness: ["Falhas de disponibilidade (503)", "Ambas as dependências", "Dependência desconhecida"], backupAge: "Idade da cópia na verificação",
  },
  ca: {
    title: "Estat operatiu", open: "Mostra l’estat operatiu", refresh: "Actualitza els resultats", close: "Tanca els resultats",
    sections: ["Disponibilitat del servei", "Vigència de les còpies", "Cua de correu", "Conciliació profunda", "Indicadors D5 · 15 minuts"],
    statuses: ["Correcte", "Requereix atenció", "Sense dades", "Dades caducades"],
    dependencies: ["Base de dades", "Objectes privats"], emailCounts: ["Fallits", "Endarrerits"],
    deepCounts: ["Esperats", "Emmagatzemats", "Absents", "Orfes", "No coincidents"],
    d5Counts: ["Conflictes d’exclusió", "Sondejos d’escàners", "Blocatges temporals", "Errors repetits de validació", "Verificacions addicionals rebutjades"],
    readiness: ["Errors de disponibilitat (503)", "Totes dues dependències", "Dependència desconeguda"], backupAge: "Antiguitat de la còpia en comprovar-la",
  },
  fr: {
    title: "État opérationnel", open: "Afficher l’état opérationnel", refresh: "Actualiser les résultats", close: "Fermer les résultats",
    sections: ["Disponibilité du service", "Fraîcheur des sauvegardes", "File d’attente des courriels", "Rapprochement approfondi", "Indicateurs D5 · 15 minutes"],
    statuses: ["Normal", "Attention requise", "Aucune donnée", "Données périmées"],
    dependencies: ["Base de données", "Objets privés"], emailCounts: ["En échec", "En retard"],
    deepCounts: ["Attendus", "Stockés", "Manquants", "Orphelins", "Non concordants"],
    d5Counts: ["Conflits de verrouillage", "Sondages de scanners", "Blocages temporaires", "Échecs répétés de validation", "Vérifications supplémentaires rejetées"],
    readiness: ["Échecs de disponibilité (503)", "Les deux dépendances", "Dépendance inconnue"], backupAge: "Âge de la sauvegarde lors du contrôle",
  },
  it: {
    title: "Stato operativo", open: "Mostra lo stato operativo", refresh: "Aggiorna i risultati", close: "Chiudi i risultati",
    sections: ["Disponibilità del servizio", "Attualità dei backup", "Coda delle email", "Riconciliazione approfondita", "Indicatori D5 · 15 minuti"],
    statuses: ["Regolare", "Richiede attenzione", "Nessun dato", "Dati scaduti"],
    dependencies: ["Database", "Oggetti privati"], emailCounts: ["Non riuscite", "In ritardo"],
    deepCounts: ["Attesi", "Archiviati", "Mancanti", "Orfani", "Non corrispondenti"],
    d5Counts: ["Conflitti di esclusione", "Sondaggi degli scanner", "Blocchi temporanei", "Errori ripetuti di convalida", "Verifiche aggiuntive rifiutate"],
    readiness: ["Errori di disponibilità (503)", "Entrambe le dipendenze", "Dipendenza sconosciuta"], backupAge: "Età del backup al controllo",
  },
  eu: {
    title: "Egoera operatiboa", open: "Ikusi egoera operatiboa", refresh: "Eguneratu emaitzak", close: "Itxi emaitzak",
    sections: ["Zerbitzuaren erabilgarritasuna", "Babeskopien antzinatasuna", "Posta-ilara", "Adiskidetze sakona", "D5 adierazleak · 15 minutu"],
    statuses: ["Ondo", "Arreta behar du", "Daturik ez", "Datu zaharkituak"],
    dependencies: ["Datu-basea", "Objektu pribatuak"], emailCounts: ["Huts egindakoak", "Atzeratuak"],
    deepCounts: ["Espero zirenak", "Gordetakoak", "Falta direnak", "Umezurtzak", "Bat ez datozenak"],
    d5Counts: ["Blokeo-gatazkak", "Eskanerren zundaketak", "Aldi baterako blokeoak", "Balidazio-hutsegite errepikatuak", "Baztertutako egiaztapen gehigarriak"],
    readiness: ["Erabilgarritasun-hutsegiteak (503)", "Bi mendekotasunak", "Mendekotasun ezezaguna"], backupAge: "Babeskopiaren adina egiaztatzean",
  },
  oc: {
    title: "Estat operatiu", open: "Veir er estat operatiu", refresh: "Actualizar es resultats", close: "Barrar es resultats",
    sections: ["Disponibilitat deth servici", "Vigéncia des còpies", "Cua de corrèu", "Reconciliacion prigonda", "Indicadors D5 · 15 minutes"],
    statuses: ["Corrècte", "Demane atencion", "Sense donades", "Donades caducades"],
    dependencies: ["Basa de donades", "Objèctes privats"], emailCounts: ["Falhits", "En retard"],
    deepCounts: ["Demoradi", "Emmagazinadi", "Absents", "Orfalins", "Non coincidents"],
    d5Counts: ["Conflictes de blocatge", "Sondatges d’escanejadors", "Blocatges temporaus", "Errors repetidi de validacion", "Verificacions addicionaus refusades"],
    readiness: ["Errors de disponibilitat (503)", "Es dues dependéncies", "Dependéncia desconeishuda"], backupAge: "Antiquitat dera còpia en verificar-la",
  },
  zh: {
    title: "运行状态", open: "查看运行状态", refresh: "刷新结果", close: "关闭结果",
    sections: ["服务可用性", "备份时效", "邮件队列", "深度核对", "D5 指标 · 15 分钟"],
    statuses: ["正常", "需要处理", "暂无数据", "数据已过期"],
    dependencies: ["数据库", "私有对象"], emailCounts: ["失败", "逾期"],
    deepCounts: ["预期", "已存储", "缺失", "孤立", "不匹配"],
    d5Counts: ["租约冲突", "扫描探测", "临时封禁", "重复验证失败", "管理员通行密钥二次验证被拒"],
    readiness: ["就绪检查失败 (503)", "两项依赖", "未知依赖"], backupAge: "检查时距备份的时长",
  },
};

export default function AdminServiceHealth({ busy, run }: {
  busy: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
}) {
  const { locale } = useLocale();
  const words = copy[locale];
  const [results, setResults] = useState<AdminHealth | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const opening = useRef(false);
  const number = new Intl.NumberFormat(intlLocale(locale));

  useEffect(() => {
    if (results && opening.current) {
      opening.current = false;
      heading.current?.focus();
    }
  }, [results]);

  function load() {
    opening.current = results === null;
    void run(async () => setResults(await serverApi.adminHealth()));
  }

  function facts(labels: readonly string[], values: readonly ReactNode[]) {
    return <dl className="server-admin-account-facts">
      {labels.map((label, index) => <div key={label}>
        <dt>{label}</dt><dd>{values[index]}</dd>
      </div>)}
    </dl>;
  }

  function status(value: string) {
    return words.statuses[value === "ready" ? 0 : 1];
  }

  function report(title: string, value: AdminHealth["backup" | "email" | "deep" | "d5"], content: ReactNode) {
    return <section>
      <h4>{title}</h4>
      {value.state !== "current" && <p>{words.statuses[value.state === "missing" ? 2 : 3]}</p>}
      {value.checked_at && <time dateTime={value.checked_at}>{formatLocalDateTime(value.checked_at, locale)}</time>}
      {content}
    </section>;
  }

  return <section className="server-admin-accounts" aria-labelledby="admin-health-heading" aria-busy={busy}>
    <h3 id="admin-health-heading" ref={heading} tabIndex={-1}>{words.title}</h3>
    {!results ? <button ref={openButton} type="button" disabled={busy} onClick={load}>{words.open}</button> : <>
      <section>
        <h4>{words.sections[0]}</h4>
        <time dateTime={results.service.checked_at}>{formatLocalDateTime(results.service.checked_at, locale)}</time>
        {facts(words.dependencies, [status(results.service.database), status(results.service.private_objects)])}
      </section>
      {report(words.sections[1], results.backup, results.backup.state === "current" && <>
        <p>{status(results.backup.status)}</p>
        {facts([words.backupAge], [results.backup.age_seconds === null ? words.statuses[2]
          : new Intl.NumberFormat(intlLocale(locale), { style: "unit", unit: "hour", maximumFractionDigits: 1 })
            .format(results.backup.age_seconds / 3600)])}
      </>)}
      {report(words.sections[2], results.email, results.email.state === "current" && <>
        <p>{status(results.email.status)}</p>
        {facts(words.emailCounts, [results.email.failed, results.email.overdue].map(number.format))}
      </>)}
      {report(words.sections[3], results.deep, results.deep.state === "current" && <>
        <p>{status(results.deep.status)}</p>
        {facts(words.deepCounts, [
          results.deep.expected, results.deep.stored, results.deep.missing, results.deep.orphaned, results.deep.mismatched,
        ].map(number.format))}
      </>)}
      {report(words.sections[4], results.d5, results.d5.state === "current" && <>
        {facts(["HTTP 429", "HTTP 503", ...words.d5Counts, "HTTP 5xx"], [
          results.d5.totals.http_429, results.d5.totals.http_503, results.d5.totals.lease_conflicts,
          results.d5.totals.scanner_probes, results.d5.totals.temporary_bans,
          results.d5.totals.repeated_validation_failures, results.d5.totals.admin_step_up_rejected,
          results.d5.totals.http_5xx,
        ].map(number.format))}
        <h5>{words.readiness[0]}</h5>
        {facts([...words.dependencies, ...words.readiness.slice(1)], [
          results.d5.readiness_503.readiness_database, results.d5.readiness_503.readiness_private_objects,
          results.d5.readiness_503.readiness_database_private_objects, results.d5.readiness_503.readiness_legacy_unknown,
        ].map(number.format))}
      </>)}
      <div className="server-admin-account-pages">
        <button type="button" disabled={busy} onClick={load}>{words.refresh}</button>
        <button type="button" disabled={busy} onClick={() => {
          setResults(null);
          requestAnimationFrame(() => openButton.current?.focus());
        }}>{words.close}</button>
      </div>
    </>}
  </section>;
}
