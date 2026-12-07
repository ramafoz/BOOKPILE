import { type FormEvent, useState } from "react";
import { useLocale } from "./LocaleContext";
import type { AppLocale } from "./locale";
import { type AdminAccountAction, type AdminAccountDetail, type AdminAccountReason, ServerApiError, serverApi } from "./serverApi";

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

type ConfirmationError = "confirmation_incorrect" | "confirmation_expired" | "confirmation_required"
  | "action_authorization_expired" | "account_action_unavailable";
type ConfirmationCopy = { reference: string; resend: string; errors: Record<ConfirmationError, string> };

const confirmationCopy: Record<AppLocale, ConfirmationCopy> = {
  en: { reference: "Email reference", resend: "Send a new code", errors: {
    confirmation_incorrect: "The code is incorrect. Check the email reference and try again.",
    confirmation_expired: "The code has expired. Request a new one.",
    confirmation_required: "This confirmation is no longer available. Request a new code.",
    action_authorization_expired: "Key verification expired. Verify with your key again.",
    account_action_unavailable: "This action is unavailable. Reopen the account detail to check its current state.",
  } },
  es: { reference: "Referencia del correo", resend: "Enviar un código nuevo", errors: {
    confirmation_incorrect: "El código es incorrecto. Comprueba la referencia del correo y vuelve a intentarlo.",
    confirmation_expired: "El código ha caducado. Solicita uno nuevo.",
    confirmation_required: "Esta confirmación ya no está disponible. Solicita un código nuevo.",
    action_authorization_expired: "La comprobación con la llave caducó. Vuelve a verificarte con ella.",
    account_action_unavailable: "La acción no está disponible. Vuelve a abrir la ficha para comprobar el estado de la cuenta.",
  } },
  gl: { reference: "Referencia do correo", resend: "Enviar un código novo", errors: {
    confirmation_incorrect: "O código é incorrecto. Comproba a referencia do correo e téntao de novo.",
    confirmation_expired: "O código caducou. Solicita un novo.",
    confirmation_required: "Esta confirmación xa non está dispoñible. Solicita un código novo.",
    action_authorization_expired: "A comprobación coa chave caducou. Verifícate coa chave de novo.",
    account_action_unavailable: "A acción non está dispoñible. Volve abrir a ficha para comprobar o estado da conta.",
  } },
  pt: { reference: "Referência do e-mail", resend: "Enviar um novo código", errors: {
    confirmation_incorrect: "O código está incorreto. Verifique a referência do e-mail e tente novamente.",
    confirmation_expired: "O código expirou. Peça um novo.",
    confirmation_required: "Esta confirmação já não está disponível. Peça um novo código.",
    action_authorization_expired: "A verificação com a chave expirou. Verifique novamente com a chave.",
    account_action_unavailable: "A ação está indisponível. Volte a abrir a ficha para verificar o estado da conta.",
  } },
  ca: { reference: "Referència del correu", resend: "Envia un codi nou", errors: {
    confirmation_incorrect: "El codi és incorrecte. Comprova la referència del correu i torna-ho a provar.",
    confirmation_expired: "El codi ha caducat. Demana'n un de nou.",
    confirmation_required: "Aquesta confirmació ja no està disponible. Demana un codi nou.",
    action_authorization_expired: "La verificació amb la clau ha caducat. Verifica amb la clau de nou.",
    account_action_unavailable: "L'acció no està disponible. Torna a obrir la fitxa per comprovar l'estat del compte.",
  } },
  it: { reference: "Riferimento dell’e-mail", resend: "Invia un nuovo codice", errors: {
    confirmation_incorrect: "Il codice è errato. Controlla il riferimento dell’e-mail e riprova.",
    confirmation_expired: "Il codice è scaduto. Richiedine uno nuovo.",
    confirmation_required: "Questa conferma non è più disponibile. Richiedi un nuovo codice.",
    action_authorization_expired: "La verifica con la chiave è scaduta. Verifica di nuovo con la chiave.",
    account_action_unavailable: "L’azione non è disponibile. Riapri la scheda per controllare lo stato dell’account.",
  } },
  fr: { reference: "Référence du courriel", resend: "Envoyer un nouveau code", errors: {
    confirmation_incorrect: "Le code est incorrect. Vérifiez la référence du courriel et réessayez.",
    confirmation_expired: "Le code a expiré. Demandez-en un nouveau.",
    confirmation_required: "Cette confirmation est indisponible. Demandez un nouveau code.",
    action_authorization_expired: "La vérification par clé a expiré. Vérifiez à nouveau avec la clé.",
    account_action_unavailable: "Cette action est indisponible. Rouvrez la fiche pour vérifier l’état du compte.",
  } },
  eu: { reference: "Mezuaren erreferentzia", resend: "Bidali kode berria", errors: {
    confirmation_incorrect: "Kodea okerra da. Egiaztatu mezuaren erreferentzia eta saiatu berriro.",
    confirmation_expired: "Kodea iraungi da. Eskatu berri bat.",
    confirmation_required: "Berrespen hau ez dago erabilgarri. Eskatu kode berri bat.",
    action_authorization_expired: "Gako bidezko egiaztapena iraungi da. Egiaztatu berriro gakoarekin.",
    account_action_unavailable: "Ekintza ez dago erabilgarri. Ireki kontuaren fitxa berriro egoera egiaztatzeko.",
  } },
  oc: { reference: "Referéncia deth corrèu", resend: "Enviar un còdi nau", errors: {
    confirmation_incorrect: "Eth còdi ei incorrècte. Comprova era referéncia deth corrèu e torna a provar.",
    confirmation_expired: "Eth còdi a caducat. Demana-ne un de nau.",
    confirmation_required: "Aguesta confirmacion non ei disponibla. Demana un còdi nau.",
    action_authorization_expired: "Era verificacion damb era clau a caducat. Verifica de nau damb era clau.",
    account_action_unavailable: "Era accion non ei disponibla. Torna a daurir era ficha entà comprobar er estat deth compde.",
  } },
  zh: { reference: "邮件参考号", resend: "发送新验证码", errors: {
    confirmation_incorrect: "验证码不正确。请核对邮件参考号并重试。",
    confirmation_expired: "验证码已过期。请申请新验证码。",
    confirmation_required: "此确认已不可用。请申请新验证码。",
    action_authorization_expired: "通行密钥验证已过期。请重新验证。",
    account_action_unavailable: "此操作不可用。请重新打开账户详情，查看当前状态。",
  } },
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
  const confirmationWords = confirmationCopy[locale];
  const [action, setAction] = useState<AdminAccountAction | null>(null);
  const [reason, setReason] = useState<AdminAccountReason | "">("");
  const [reference, setReference] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [done, setDone] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const codeSent = reference !== null;

  function reset() {
    setAction(null);
    setReason("");
    setReference(null);
    setCode("");
    setActionError(null);
  }

  if (account.is_system_admin || !["active", "suspended"].includes(account.state)) return null;

  const stateAction = account.state === "active" ? "suspend" : "reactivate";
  const unavailable = !account.state_confirmation_available ? words.unavailable
    : stateAction === "suspend" && !account.suspension_review_available ? reviewUnavailable[locale] : null;

  async function withActionFeedback(operation: () => Promise<void>) {
    setActionError(null);
    try {
      await operation();
    } catch (error) {
      const code = error instanceof ServerApiError && error.status === 409 ? error.code : null;
      if (!code || !Object.hasOwn(confirmationWords.errors, code)) throw error;
      if (code === "confirmation_expired" || code === "confirmation_required") setReference(null);
      setActionError(confirmationWords.errors[code as ConfirmationError]);
    }
  }

  function requestCode(action: Exclude<AdminAccountAction, "revoke_sessions">, reason: AdminAccountReason) {
    void run(() => withActionFeedback(async () => {
      const result = await serverApi.requestAdminAccountStateConfirmation(account.account_id, action, reason);
      setCode("");
      setReference(result.reference);
    }));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!action || !reason) return;
    if (action !== "revoke_sessions" && !codeSent) {
      requestCode(action, reason);
      return;
    }
    const confirmation = action === "revoke_sessions" ? undefined : code.trim();
    void run(() => withActionFeedback(async () => {
      await verifyWithKey();
      setCode("");
      await serverApi.applyAdminAccountAction(account.account_id, action, reason, confirmation);
      onApplied(action);
      reset();
      setDone(true);
    }));
  }

  return <>
    {done && <p className="server-message success" role="status">{words.done}</p>}
    {actionError && <p className="server-message error" role="alert">{actionError}</p>}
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
          <p role="status">{words.sent} {confirmationWords.reference} <strong>{reference}</strong></p>
          <label className="server-field">
            <span>{words.code}</span>
            <input required type="password" autoComplete="one-time-code" maxLength={128} value={code}
              onChange={(event) => setCode(event.target.value)} />
          </label>
        </>}
        <button type="submit" disabled={!reason}>{action === "revoke_sessions" || codeSent ? words.confirm : words.send}</button>
        {codeSent && action !== "revoke_sessions" && reason && <button type="button"
          onClick={() => requestCode(action, reason)}>{confirmationWords.resend}</button>}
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
