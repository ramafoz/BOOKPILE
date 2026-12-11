import { type FormEvent, useEffect, useState } from "react";
import AdminAccountDirectory from "./AdminAccountDirectory";
import AdminSecurityCases from "./AdminSecurityCases";
import AdminServiceHealth from "./AdminServiceHealth";
import AdminStorageCapacityView from "./AdminStorageCapacity";
import { authenticatedCopy } from "./authenticatedCopy";
import { privateAccountInvitationLink } from "./invitationCopy";
import { useLocale } from "./LocaleContext";
import { type AppLocale, formatLocalDateTime, intlLocale } from "./locale";
import { type CreatedAdminAccountInvitation, ServerApiError, serverApi } from "./serverApi";

type AccessCopy = {
  title: string;
  useKey: string;
  registerKey: string;
  code: string;
  registered: string;
  check: string;
  end: string;
  expires: string;
  browser: string;
};

const copy: Record<AppLocale, AccessCopy> = {
  en: { title: "Platform access", useKey: "Use a passkey or security key", registerKey: "Register the first key", code: "Operator email confirmation code", registered: "Key registered. Continue to sign in with it.", check: "Check admin session", end: "End admin session", expires: "Session expires at", browser: "Open this page in a current browser over HTTPS." },
  gl: { title: "Acceso á plataforma", useKey: "Usar unha chave de acceso ou de seguridade", registerKey: "Rexistrar a primeira chave", code: "Código de confirmación do correo do operador", registered: "Chave rexistrada. Continúa para iniciar sesión con ela.", check: "Comprobar a sesión administrativa", end: "Pechar a sesión administrativa", expires: "A sesión caduca ás", browser: "Abre esta páxina nun navegador actualizado mediante HTTPS." },
  es: { title: "Acceso a la plataforma", useKey: "Usar una llave de acceso o de seguridad", registerKey: "Registrar la primera llave", code: "Código de confirmación del correo del operador", registered: "Llave registrada. Continúa para iniciar sesión con ella.", check: "Comprobar la sesión administrativa", end: "Cerrar la sesión administrativa", expires: "La sesión caduca a las", browser: "Abre esta página en un navegador actualizado mediante HTTPS." },
  pt: { title: "Acesso à plataforma", useKey: "Usar uma chave de acesso ou de segurança", registerKey: "Registar a primeira chave", code: "Código de confirmação do correio do operador", registered: "Chave registada. Continua para iniciar sessão com ela.", check: "Verificar a sessão administrativa", end: "Terminar a sessão administrativa", expires: "A sessão expira às", browser: "Abre esta página num navegador atualizado através de HTTPS." },
  ca: { title: "Accés a la plataforma", useKey: "Fes servir una clau d’accés o de seguretat", registerKey: "Registra la primera clau", code: "Codi de confirmació del correu de l’operador", registered: "Clau registrada. Continua per iniciar-hi la sessió.", check: "Comprova la sessió administrativa", end: "Tanca la sessió administrativa", expires: "La sessió caduca a les", browser: "Obre aquesta pàgina en un navegador actualitzat mitjançant HTTPS." },
  it: { title: "Accesso alla piattaforma", useKey: "Usa una passkey o una chiave di sicurezza", registerKey: "Registra la prima chiave", code: "Codice di conferma inviato all’operatore", registered: "Chiave registrata. Continua per accedere con la chiave.", check: "Controlla la sessione amministrativa", end: "Termina la sessione amministrativa", expires: "La sessione scade alle", browser: "Apri questa pagina in un browser aggiornato tramite HTTPS." },
  fr: { title: "Accès à la plateforme", useKey: "Utiliser une clé d’accès ou de sécurité", registerKey: "Enregistrer la première clé", code: "Code de confirmation envoyé à l’opérateur", registered: "Clé enregistrée. Continuez pour vous connecter avec cette clé.", check: "Vérifier la session d’administration", end: "Fermer la session d’administration", expires: "La session expire à", browser: "Ouvrez cette page en HTTPS dans un navigateur à jour." },
  eu: { title: "Plataformarako sarbidea", useKey: "Erabili sarbide-gakoa edo segurtasun-gakoa", registerKey: "Erregistratu lehen gakoa", code: "Operadorearen posta elektronikoko berrespen-kodea", registered: "Gakoa erregistratu da. Jarraitu gakoarekin saioa hasteko.", check: "Egiaztatu administrazio-saioa", end: "Amaitu administrazio-saioa", expires: "Saioa iraungitzeko ordua", browser: "Ireki orri hau nabigatzaile eguneratu batean HTTPS bidez." },
  oc: { title: "Accès ara plataforma", useKey: "Utiliza ua clau d’accès o de seguretat", registerKey: "Registra era prumèra clau", code: "Còdi de confirmacion deth corrèu der operador", registered: "Clau registrada. Contunha entà iniciar era session damb era clau.", check: "Verifica era session administrativa", end: "Barra era session administrativa", expires: "Era session expire tàs", browser: "Daurís aguesta pagina en un navegador actualizat per HTTPS." },
  zh: { title: "平台访问", useKey: "使用通行密钥或安全密钥", registerKey: "注册首个密钥", code: "操作员邮件确认码", registered: "密钥已注册。请继续使用该密钥登录。", check: "检查管理会话", end: "结束管理会话", expires: "会话到期时间", browser: "请使用最新版本的浏览器通过 HTTPS 打开此页面。" },
};

const invitationCopy: Record<AppLocale, { id: string; revoke: string; done: string }> = {
  en: { id: "Account invitation ID", revoke: "Verify with key and revoke invitation", done: "Invitation revoked." },
  gl: { id: "ID da invitación de conta", revoke: "Verificar coa chave e revogar a invitación", done: "Invitación revogada." },
  es: { id: "ID de la invitación de cuenta", revoke: "Verificar con la llave y revocar la invitación", done: "Invitación revocada." },
  pt: { id: "ID do convite de conta", revoke: "Verificar com a chave e revogar o convite", done: "Convite revogado." },
  ca: { id: "ID de la invitació de compte", revoke: "Verifica amb la clau i revoca la invitació", done: "Invitació revocada." },
  it: { id: "ID dell’invito per l’account", revoke: "Verifica con la chiave e revoca l’invito", done: "Invito revocato." },
  fr: { id: "Identifiant de l’invitation à créer un compte", revoke: "Vérifier avec la clé et révoquer l’invitation", done: "Invitation révoquée." },
  eu: { id: "Konturako gonbidapenaren IDa", revoke: "Egiaztatu gakoarekin eta baliogabetu gonbidapena", done: "Gonbidapena baliogabetu da." },
  oc: { id: "ID dera invitacion de compde", revoke: "Verificar damb era clau e revocar era invitacion", done: "Invitacion revocada." },
  zh: { id: "账户邀请编号", revoke: "使用通行密钥验证并撤销邀请", done: "邀请已撤销。" },
};

const invitationManagement: Record<AppLocale, [title: string, open: string]> = {
  en: ["Invitation management", "Manage invitations"],
  gl: ["Xestión de invitacións", "Xestionar invitacións"],
  es: ["Gestión de invitaciones", "Gestionar invitaciones"],
  pt: ["Gestão de convites", "Gerir convites"],
  ca: ["Gestió d’invitacions", "Gestiona les invitacions"],
  it: ["Gestione degli inviti", "Gestisci gli inviti"],
  fr: ["Gestion des invitations", "Gérer les invitations"],
  eu: ["Gonbidapenen kudeaketa", "Kudeatu gonbidapenak"],
  oc: ["Gestion des invitacions", "Gestionar es invitacions"],
  zh: ["邀请管理", "管理邀请"],
};

const recoveryVerification: Record<AppLocale, [action: string, done: string]> = {
  en: ["Verify passkey to issue recovery codes", "Key verified. Complete the host operation within five minutes."],
  gl: ["Verificar a chave para emitir códigos de recuperación", "Chave verificada. Completa a operación no servidor en cinco minutos."],
  es: ["Verificar la passkey para crear códigos de recuperación", "Passkey verificada. Completa la operación en el servidor en cinco minutos."],
  pt: ["Verificar a chave para emitir códigos de recuperação", "Chave verificada. Conclui a operação no servidor em cinco minutos."],
  ca: ["Verifica la clau per crear codis de recuperació", "Clau verificada. Completa l’operació al servidor en cinc minuts."],
  it: ["Verifica la passkey per creare i codici di recupero", "Chiave verificata. Completa l’operazione sul server entro cinque minuti."],
  fr: ["Vérifier la clé pour créer des codes de récupération", "Clé vérifiée. Terminez l’opération sur le serveur dans les cinq minutes."],
  eu: ["Egiaztatu gakoa berreskuratze-kodeak sortzeko", "Gakoa egiaztatu da. Osatu zerbitzariko eragiketa bost minutuan."],
  oc: ["Verificar era clau entà crear còdis de recuperacion", "Clau verificada. Acaba era operacion en servidor en cinc menutes."],
  zh: ["验证通行密钥以创建恢复代码", "密钥已验证。请在五分钟内完成服务器操作。"],
};

export default function AdminAccessPage() {
  const { locale, t } = useLocale();
  const words = copy[locale];
  const invitationWords = invitationCopy[locale];
  const [verifyRecovery, recoveryVerifiedText] = recoveryVerification[locale];
  const [invitationHeading, manageInvitations] = invitationManagement[locale];
  const invitationText = authenticatedCopy(locale);
  const [options, setOptions] = useState<Awaited<ReturnType<typeof serverApi.adminOptions>> | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [registered, setRegistered] = useState(false);
  const [expires, setExpires] = useState<string | null>(null);
  const [securityCasesEnabled, setSecurityCasesEnabled] = useState(false);
  const [securityIpRevealEnabled, setSecurityIpRevealEnabled] = useState(false);
  const [invitationId, setInvitationId] = useState("");
  const [invitationRevoked, setInvitationRevoked] = useState(false);
  const [createdInvitation, setCreatedInvitation] = useState<CreatedAdminAccountInvitation | null>(null);
  const [copyStatus, setCopyStatus] = useState<"copied" | "failed" | null>(null);
  const [recoveryVerifiedUntil, setRecoveryVerifiedUntil] = useState<number | null>(null);

  useEffect(() => {
    if (!expires) return;
    const timer = window.setTimeout(clearSession, Math.max(0, Date.parse(expires) - Date.now()));
    return () => window.clearTimeout(timer);
  }, [expires]);

  useEffect(() => {
    if (recoveryVerifiedUntil === null) return;
    const timer = window.setTimeout(() => setRecoveryVerifiedUntil(null), Math.max(0, recoveryVerifiedUntil - Date.now()));
    return () => window.clearTimeout(timer);
  }, [recoveryVerifiedUntil]);

  useEffect(() => {
    function clearRestoredPage(event: PageTransitionEvent) {
      if (event.persisted) clearSession();
    }
    window.addEventListener("pageshow", clearRestoredPage);
    return () => window.removeEventListener("pageshow", clearRestoredPage);
  }, []);

  function clearSession() {
    setExpires(null);
    setSecurityCasesEnabled(false);
    setSecurityIpRevealEnabled(false);
    setCreatedInvitation(null);
    setCopyStatus(null);
    setRecoveryVerifiedUntil(null);
  }

  async function checkSession() {
    const session = await serverApi.adminSession();
    setExpires(session.expires_at);
    setSecurityCasesEnabled(session.security_cases_enabled === true);
    setSecurityIpRevealEnabled(session.security_ip_reveal_enabled === true);
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (caught) {
      setError(t(caught instanceof ServerApiError && caught.status === 429 ? "tooManyAttempts" : "actionFailed"));
    } finally {
      setBusy(false);
    }
  }

  function runSessionAction(action: () => Promise<void>) {
    return run(async () => {
      try {
        await action();
      } catch (caught) {
        if (caught instanceof ServerApiError && [401, 403, 404].includes(caught.status)) clearSession();
        throw caught;
      }
    });
  }

  const supported = window.isSecureContext && typeof PublicKeyCredential !== "undefined"
    && typeof PublicKeyCredential.parseCreationOptionsFromJSON === "function"
    && typeof PublicKeyCredential.parseRequestOptionsFromJSON === "function"
    && typeof PublicKeyCredential.prototype.toJSON === "function";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!options) return;
    setOptions(null);
    setCode("");
    void run(async () => {
      const credential = options.ceremony === "registration"
        ? await navigator.credentials.create({ publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(options.public_key) })
        : await navigator.credentials.get({ publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options.public_key) });
      if (!(credential instanceof PublicKeyCredential)) throw new Error();
      const result = await serverApi.verifyAdminAccess(credential.toJSON(), code || undefined);
      setRegistered(result.registered);
      if (!result.registered) await checkSession();
    });
  }

  function createInvitation() {
    if (!expires) return;
    setCreatedInvitation(null);
    setCopyStatus(null);
    setInvitationRevoked(false);
    void runSessionAction(async () => {
      const invitation = await serverApi.createAdminAccountInvitation();
      if (Date.now() >= Date.parse(expires)) return;
      setInvitationId(invitation.invitation_id);
      setCreatedInvitation(invitation);
    });
  }

  const invitationLink = createdInvitation
    ? privateAccountInvitationLink(window.location.origin, createdInvitation.raw_token)
    : null;

  async function copyInvitation(link: string) {
    try {
      await navigator.clipboard.writeText(link);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
  }

  async function verifyWithKey() {
    const options = await serverApi.adminStepUpOptions();
    const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(options.public_key);
    const credential = await navigator.credentials.get({ publicKey });
    if (!(credential instanceof PublicKeyCredential)) throw new Error();
    await serverApi.verifyAdminStepUp(credential.toJSON());
  }

  function revokeInvitation(event: FormEvent) {
    event.preventDefault();
    setInvitationRevoked(false);
    void run(async () => {
      await verifyWithKey();
      await serverApi.revokeAdminAccountInvitation(invitationId);
      if (invitationId === createdInvitation?.invitation_id) {
        setCreatedInvitation(null);
        setCopyStatus(null);
      }
      setInvitationId("");
      setInvitationRevoked(true);
    });
  }

  return <section className="server-auth-card" aria-labelledby="admin-access-heading">
    <h2 id="admin-access-heading">{words.title}</h2>
    {!supported && <p>{words.browser}</p>}
    {error && <p className="server-message error" role="alert">{error}</p>}
    {registered && <p className="server-message success" role="status">{words.registered}</p>}
    {expires && <p role="status">{words.expires} {new Date(expires).toLocaleTimeString(intlLocale(locale))}</p>}
    {expires && <div className="server-admin-sections">
      {supported && <div className="server-form">
        <button type="button" disabled={busy} onClick={() => {
          setRecoveryVerifiedUntil(null);
          void runSessionAction(async () => {
            await verifyWithKey();
            setRecoveryVerifiedUntil(Date.now() + 5 * 60 * 1000);
          });
        }}>{verifyRecovery}</button>
        {recoveryVerifiedUntil !== null && <p role="status">{recoveryVerifiedText}</p>}
      </div>}
      <AdminServiceHealth busy={busy} run={runSessionAction} />
      <AdminStorageCapacityView busy={busy} run={runSessionAction} />
      <AdminAccountDirectory busy={busy} run={runSessionAction}
        verifyWithKey={supported ? verifyWithKey : undefined} />
      {securityCasesEnabled && <AdminSecurityCases busy={busy} run={runSessionAction}
        verifyWithKey={supported && securityIpRevealEnabled ? verifyWithKey : undefined} />}
      {supported && <section className="server-admin-accounts" aria-labelledby="admin-invitations-heading">
        <h3 id="admin-invitations-heading">{invitationHeading}</h3>
        <details className="server-admin-disclosure">
          <summary>{manageInvitations}</summary>
          <div className="server-admin-disclosure-content">
            <div className="server-form">
              <button type="button" disabled={busy} onClick={createInvitation}>
                {invitationText("createAccountInvitation")}
              </button>
              {createdInvitation && invitationLink && <>
                <p className="server-message success" role="status">{invitationText("invitationReady")}</p>
                <label className="server-field">
                  <span>{invitationText("invitationLink")}</span>
                  <input readOnly autoComplete="off" value={invitationLink} onFocus={(event) => event.currentTarget.select()} />
                </label>
                <button type="button" onClick={() => void copyInvitation(invitationLink)}>{invitationText("copyLinkOnly")}</button>
                <small>{invitationText("invitationExpires", { date: formatLocalDateTime(createdInvitation.expires_at, locale) })}</small>
                {copyStatus === "copied" && <p role="status">{invitationText("copied", { label: invitationText("invitationLink") })}</p>}
                {copyStatus === "failed" && <p role="alert">{invitationText("clipboardFailed")}</p>}
              </>}
            </div>
            <form className="server-form" onSubmit={revokeInvitation}>
              <label className="server-field">
                <span>{invitationWords.id}</span>
                <input autoComplete="off" required maxLength={36} disabled={busy}
                  pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
                  value={invitationId} onChange={(event) => {
                    setInvitationId(event.target.value.trim());
                    setInvitationRevoked(false);
                  }} />
              </label>
              <button type="submit" disabled={busy}>{invitationWords.revoke}</button>
              {invitationRevoked && <p className="server-message success" role="status">{invitationWords.done}</p>}
            </form>
          </div>
        </details>
      </section>}
    </div>}
    {supported && !expires && (options ? <form className="server-form" onSubmit={submit}>
      {options.ceremony === "registration" && <label className="server-field">
        <span>{words.code}</span>
        <input type="password" autoComplete="off" required maxLength={128} value={code}
          onChange={(event) => setCode(event.target.value)} />
      </label>}
      <button type="submit" className="server-submit" disabled={busy}>
        {options.ceremony === "registration" ? words.registerKey : words.useKey}
      </button>
    </form> : <button className="server-submit" type="button" disabled={busy}
      onClick={() => { void run(async () => { setRegistered(false); setOptions(await serverApi.adminOptions()); }); }}>
      {words.useKey}
    </button>)}
    <div className="server-card-links">
      <button type="button" disabled={busy} onClick={() => { void run(async () => {
        clearSession();
        await checkSession();
      }); }}>{words.check}</button>
      <button type="button" disabled={busy} onClick={() => { void run(async () => {
        clearSession();
        await serverApi.adminLogout();
      }); }}>{words.end}</button>
      <a href="/">BOOKPILE</a>
    </div>
  </section>;
}
