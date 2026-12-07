import { type FormEvent, useState } from "react";
import { useLocale } from "./LocaleContext";
import type { AppLocale } from "./locale";
import { type AdminAccountAction, type AdminAccountDetail, type AdminAccountReason, serverApi } from "./serverApi";

const reasons: AdminAccountReason[] = ["account-security", "policy-violation", "support-request", "review-complete"];

const reviewUnavailable: Record<AppLocale, string> = {
  en: "Set a review mailbox before suspending an account.",
  es: "Configura un buzón de revisión para poder suspender una cuenta.",
  gl: "Configura unha caixa de correo de revisión para poder suspender unha conta.",
  pt: "Configure uma caixa de correio para pedidos de revisão antes de suspender uma conta.",
  ca: "Configura una bústia de revisió abans de suspendre un compte.",
  it: "Configura una casella per le richieste di revisione prima di sospendere un account.",
  fr: "Configurez une boîte de réexamen avant de suspendre un compte.",
  eu: "Konfiguratu berrikuspenetarako postontzi bat kontu bat eten aurretik.",
  oc: "Configura ua boèta de revision abans de suspéner un compde.",
  zh: "暂停账户之前，请先配置用于接收复核请求的邮箱。",
};

type ActionCopy = {
  actions: Record<AdminAccountAction, string>;
  reasons: [string, string, string, string];
  reason: string;
  cancel: string;
  send: string;
  sent: string;
  code: string;
  confirm: string;
  done: string;
  unavailable: string;
};

const copy: Record<AppLocale, ActionCopy> = {
  en: { actions: { suspend: "Suspend account", reactivate: "Reactivate account", revoke_sessions: "Sign out on all devices" }, reasons: ["Account security", "Policy violation", "Support request", "Review complete"], reason: "Reason", cancel: "Cancel", send: "Send confirmation code", sent: "Enter the one-time code sent to the operator mailbox. It expires in ten minutes.", code: "Operator confirmation code", confirm: "Verify with key and apply", done: "Account action completed.", unavailable: "Account suspension and reactivation require an operator mailbox." },
  es: { actions: { suspend: "Suspender cuenta", reactivate: "Reactivar cuenta", revoke_sessions: "Cerrar todas las sesiones" }, reasons: ["Seguridad de la cuenta", "Incumplimiento de las normas", "Solicitud de soporte", "Revisión completada"], reason: "Motivo", cancel: "Cancelar", send: "Enviar código de confirmación", sent: "Introduce el código de un solo uso enviado al buzón del operador. Caduca en diez minutos.", code: "Código de confirmación del operador", confirm: "Verificar con la llave y aplicar", done: "Acción aplicada a la cuenta.", unavailable: "Suspender o reactivar una cuenta requiere un buzón de operador." },
  gl: { actions: { suspend: "Suspender conta", reactivate: "Reactivar conta", revoke_sessions: "Pechar todas as sesións" }, reasons: ["Seguridade da conta", "Incumprimento das normas", "Solicitude de asistencia", "Revisión completada"], reason: "Motivo", cancel: "Cancelar", send: "Enviar código de confirmación", sent: "Introduce o código dun só uso enviado á caixa de correo do operador. Caduca en dez minutos.", code: "Código de confirmación do operador", confirm: "Verificar coa chave e aplicar", done: "Acción aplicada á conta.", unavailable: "Suspender ou reactivar unha conta require unha caixa de correo do operador." },
  pt: { actions: { suspend: "Suspender conta", reactivate: "Reativar conta", revoke_sessions: "Terminar todas as sessões" }, reasons: ["Segurança da conta", "Violação das regras", "Pedido de apoio", "Revisão concluída"], reason: "Motivo", cancel: "Cancelar", send: "Enviar código de confirmação", sent: "Introduza o código de utilização única enviado para a caixa de correio do operador. Expira em dez minutos.", code: "Código de confirmação do operador", confirm: "Verificar com a chave e aplicar", done: "Ação aplicada à conta.", unavailable: "Suspender ou reativar uma conta requer uma caixa de correio do operador." },
  ca: { actions: { suspend: "Suspèn el compte", reactivate: "Reactiva el compte", revoke_sessions: "Tanca totes les sessions" }, reasons: ["Seguretat del compte", "Incompliment de les normes", "Sol·licitud de suport", "Revisió completada"], reason: "Motiu", cancel: "Cancel·la", send: "Envia el codi de confirmació", sent: "Introdueix el codi d'un sol ús enviat a la bústia de l'operador. Caduca al cap de deu minuts.", code: "Codi de confirmació de l'operador", confirm: "Verifica amb la clau i aplica", done: "Acció aplicada al compte.", unavailable: "Suspendre o reactivar un compte requereix una bústia d'operador." },
  it: { actions: { suspend: "Sospendi l’account", reactivate: "Riattiva l’account", revoke_sessions: "Termina tutte le sessioni" }, reasons: ["Sicurezza dell’account", "Violazione delle regole", "Richiesta di assistenza", "Verifica completata"], reason: "Motivo", cancel: "Annulla", send: "Invia codice di conferma", sent: "Inserisci il codice monouso inviato alla casella dell’operatore. Scade dopo dieci minuti.", code: "Codice di conferma dell’operatore", confirm: "Verifica con la chiave e applica", done: "Azione applicata all’account.", unavailable: "Per sospendere o riattivare un account serve una casella di posta per l’operatore." },
  fr: { actions: { suspend: "Suspendre le compte", reactivate: "Réactiver le compte", revoke_sessions: "Fermer toutes les sessions" }, reasons: ["Sécurité du compte", "Non-respect des règles", "Demande d’assistance", "Examen terminé"], reason: "Motif", cancel: "Annuler", send: "Envoyer le code de confirmation", sent: "Saisissez le code à usage unique envoyé à la boîte de l’opérateur. Il expire dans dix minutes.", code: "Code de confirmation de l’opérateur", confirm: "Vérifier avec la clé et appliquer", done: "Action appliquée au compte.", unavailable: "La suspension et la réactivation nécessitent une boîte de messagerie d’opérateur." },
  eu: { actions: { suspend: "Eten kontua", reactivate: "Berraktibatu kontua", revoke_sessions: "Itxi saio guztiak" }, reasons: ["Kontuaren segurtasuna", "Arauen urraketa", "Laguntza-eskaera", "Berrikuspena amaituta"], reason: "Arrazoia", cancel: "Utzi", send: "Bidali berrespen-kodea", sent: "Sartu operadorearen postontzira bidalitako erabilera bakarreko kodea. Hamar minutuan iraungiko da.", code: "Operadorearen berrespen-kodea", confirm: "Egiaztatu gakoarekin eta aplikatu", done: "Ekintza kontuan aplikatu da.", unavailable: "Kontua eten edo berraktibatzeko operadorearen postontzia behar da." },
  oc: { actions: { suspend: "Suspéner eth compde", reactivate: "Reactivar eth compde", revoke_sessions: "Barrar totes es sessions" }, reasons: ["Seguretat deth compde", "Incompliment des normes", "Sollicitud de supòrt", "Revision acabada"], reason: "Motiu", cancel: "Anullar", send: "Enviar eth còdi de confirmacion", sent: "Introduís eth còdi d’un solet us enviat ara boèta der operador. Caduca en dètz menutes.", code: "Còdi de confirmacion der operador", confirm: "Verificar damb era clau e aplicar", done: "Accion aplicada ath compde.", unavailable: "Suspéner o reactivar un compde requerís ua boèta de corrèu der operador." },
  zh: { actions: { suspend: "暂停账户", reactivate: "重新启用账户", revoke_sessions: "退出所有会话" }, reasons: ["账户安全", "违反规则", "支持请求", "审核完成"], reason: "原因", cancel: "取消", send: "发送确认码", sent: "请输入发送到操作员邮箱的一次性验证码。验证码十分钟后过期。", code: "操作员确认码", confirm: "使用通行密钥验证并执行", done: "账户操作已完成。", unavailable: "暂停或重新启用账户需要操作员邮箱。" },
};

export default function AdminAccountActions({ account, busy, run, verifyWithKey, onApplied }: {
  account: AdminAccountDetail;
  busy: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
  verifyWithKey: () => Promise<void>;
  onApplied: (action: AdminAccountAction) => void;
}) {
  const { locale } = useLocale();
  const words = copy[locale];
  const [action, setAction] = useState<AdminAccountAction | null>(null);
  const [reason, setReason] = useState<AdminAccountReason | "">("");
  const [codeSent, setCodeSent] = useState(false);
  const [code, setCode] = useState("");
  const [done, setDone] = useState(false);

  function reset() {
    setAction(null);
    setReason("");
    setCodeSent(false);
    setCode("");
  }

  if (account.is_system_admin || !["active", "suspended"].includes(account.state)) return null;

  const stateAction = account.state === "active" ? "suspend" : "reactivate";
  const unavailable = !account.state_confirmation_available ? words.unavailable
    : stateAction === "suspend" && !account.suspension_review_available ? reviewUnavailable[locale] : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!action || !reason) return;
    if (action !== "revoke_sessions" && !codeSent) {
      void run(async () => {
        await serverApi.requestAdminAccountStateConfirmation(account.account_id, action, reason);
        setCodeSent(true);
      });
      return;
    }
    const confirmation = action === "revoke_sessions" ? undefined : code.trim();
    setCode("");
    void run(async () => {
      await verifyWithKey();
      await serverApi.applyAdminAccountAction(account.account_id, action, reason, confirmation);
      onApplied(action);
      reset();
      setDone(true);
    });
  }

  return <>
    {done && <p className="server-message success" role="status">{words.done}</p>}
    {action ? <form className="server-form" onSubmit={submit}>
      <fieldset disabled={busy}>
        <legend>{words.actions[action]}</legend>
        <label className="server-field">
          <span>{words.reason}</span>
          <select required disabled={codeSent} value={reason}
            onChange={(event) => setReason(event.target.value as AdminAccountReason | "")}>
            <option value="">—</option>
            {reasons.map((value, index) => <option key={value} value={value}>{words.reasons[index]}</option>)}
          </select>
        </label>
        {codeSent && <>
          <p role="status">{words.sent}</p>
          <label className="server-field">
            <span>{words.code}</span>
            <input required type="password" autoComplete="one-time-code" maxLength={128} value={code}
              onChange={(event) => setCode(event.target.value)} />
          </label>
        </>}
        <button type="submit" disabled={!reason}>{action === "revoke_sessions" || codeSent ? words.confirm : words.send}</button>
        <button type="button" onClick={reset}>{words.cancel}</button>
      </fieldset>
    </form> : <div className="server-admin-account-pages">
      {unavailable ? <p>{unavailable}</p> : <button type="button" disabled={busy} onClick={() => {
        setDone(false);
        setAction(stateAction);
      }}>{words.actions[stateAction]}</button>}
      {account.state === "active" && <button type="button" disabled={busy} onClick={() => {
        setDone(false);
        setAction("revoke_sessions");
      }}>{words.actions.revoke_sessions}</button>}
    </div>}
  </>;
}
