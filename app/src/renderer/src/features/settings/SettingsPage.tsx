import { useEffect, useState } from 'react'
import { SincronizacaoDaAgenda } from '../accounts/SincronizacaoDaAgenda'
import type { ChaveDeConfiguracao, MudancasDeConfiguracao } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { FUSOS_SUGERIDOS, IDIOMAS, mudancasAlteradas } from './configuracoesLogica'
import { EVENTO_CONFIGURACOES_SALVAS } from './eventoDeConfiguracoes'
import { motivoDoMotor } from '../review/revisaoLogica'

type Valores = Partial<Record<ChaveDeConfiguracao, string | boolean>>

/** Intervalo entre novas tentativas enquanto o motor não responde. */
export const INTERVALO_CARREGAMENTO_MS = 1000

const CLASSE_CAMPO = 'w-full rounded border border-neutral-400 p-2'

/**
 * Tela Configurações (RF-22). Todos os campos da EF aparecem; só os da lista do motor são
 * gravados. Os demais ficam desligados até a fase que os implementa (decisão de F2-4-T04).
 */
export function SettingsPage() {
  const textos = TEXTOS.configuracoes
  const [original, setOriginal] = useState<Record<string, string> | null>(null)
  const [valores, setValores] = useState<Valores>({})
  const [erro, setErro] = useState<string | null>(null)
  const [mensagem, setMensagem] = useState<string | null>(null)
  const [chave, setChave] = useState('')
  const [consentimento, setConsentimento] = useState(false)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // O motor pode ainda não estar pronto na abertura: tenta de novo até carregar.
    const carregar = async (): Promise<void> => {
      try {
        const resultado = await window.youchannel.lerConfiguracoes()
        if (!ativo) return
        setOriginal(resultado.values)
        setValores(paraFormulario(resultado.values))
        setErro(null)
      } catch {
        if (!ativo) return
        setErro(textos.erroCarregar)
        timer = setTimeout(() => void carregar(), INTERVALO_CARREGAMENTO_MS)
      }
    }
    void carregar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [textos.erroCarregar])

  function mudar(chaveDoCampo: ChaveDeConfiguracao, valor: string | boolean) {
    setValores((atual) => ({ ...atual, [chaveDoCampo]: valor }))
    setMensagem(null)
  }

  async function salvar(): Promise<void> {
    if (!original) return
    const mudancas: MudancasDeConfiguracao = mudancasAlteradas(original, valores)
    if (Object.keys(mudancas).length === 0) {
      setMensagem(textos.nadaParaSalvar)
      return
    }
    try {
      const atualizado = await window.youchannel.gravarConfiguracoes(mudancas)
      setOriginal(atualizado.values)
      setValores(paraFormulario(atualizado.values))
      setErro(null)
      setMensagem(textos.salvo)
      window.dispatchEvent(new Event(EVENTO_CONFIGURACOES_SALVAS))
    } catch (erro) {
      setErro(motivoDoMotor(erro) ?? textos.erroSalvar)
    }
  }

  async function salvarChave(): Promise<void> {
    const provedor = String(valores.llm_provider ?? 'anthropic')
    const modelo = String(valores.llm_model ?? '').trim()
    try {
      await window.youchannel.salvarChaveLlm(provedor, modelo === '' ? null : modelo, chave)
      setChave('')
      setErro(null)
      setMensagem(textos.chaveSalva)
    } catch {
      setErro(textos.erroChave)
    }
  }

  async function baixarModelo(): Promise<void> {
    try {
      await window.youchannel.baixarModeloTranscricao(String(valores.transcription_model))
      setErro(null)
      setMensagem(textos.downloadEnfileirado)
    } catch {
      setErro(textos.erroDownload)
    }
  }

  if (original === null) {
    return (
      <section aria-labelledby="titulo-configuracoes" className="w-full max-w-2xl space-y-2">
        <h2 id="titulo-configuracoes" className="text-xl font-semibold">
          {textos.titulo}
        </h2>
        <SincronizacaoDaAgenda />
        {erro ? <p role="alert">{erro}</p> : <p>{textos.carregando}</p>}
      </section>
    )
  }

  return (
    <section aria-labelledby="titulo-configuracoes" className="w-full max-w-2xl space-y-6">
      <h2 id="titulo-configuracoes" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      {erro && <p role="alert">{erro}</p>}
      {mensagem && <p role="status">{mensagem}</p>}

      <fieldset className="space-y-3">
        <legend className="font-semibold">{textos.grupos.pastas}</legend>
        <CampoTexto
          id="pasta"
          rotulo={textos.pastaDeTrabalho}
          valor={String(valores.work_folder ?? '')}
          onMudar={(v) => mudar('work_folder', v)}
        />
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="font-semibold">{textos.grupos.redes}</legend>
        <p className="text-sm text-neutral-500">{textos.idsDasRedes.dica}</p>
        <CampoTexto
          id="oauth-google"
          rotulo={textos.idsDasRedes.google}
          valor={String(valores.oauth_google_client_id ?? '')}
          onMudar={(v) => mudar('oauth_google_client_id', v)}
        />
        <CampoTexto
          id="oauth-meta"
          rotulo={textos.idsDasRedes.meta}
          valor={String(valores.oauth_meta_app_id ?? '')}
          onMudar={(v) => mudar('oauth_meta_app_id', v)}
        />
        <CampoTexto
          id="oauth-tiktok"
          rotulo={textos.idsDasRedes.tiktok}
          valor={String(valores.oauth_tiktok_client_key ?? '')}
          onMudar={(v) => mudar('oauth_tiktok_client_key', v)}
        />
        <CampoTexto
          id="oauth-callback"
          rotulo={textos.idsDasRedes.callback}
          valor={String(valores.oauth_callback_url ?? '')}
          onMudar={(v) => mudar('oauth_callback_url', v)}
        />
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="font-semibold">{textos.grupos.llm}</legend>
        <CampoSelect
          id="provedor"
          rotulo={textos.provedor}
          valor={String(valores.llm_provider ?? 'anthropic')}
          opcoes={textos.provedores}
          onMudar={(v) => mudar('llm_provider', v)}
        />
        <CampoTexto
          id="modelo-llm"
          rotulo={textos.modeloLlm}
          ajuda={textos.modeloLlmAjuda}
          valor={String(valores.llm_model ?? '')}
          onMudar={(v) => mudar('llm_model', v)}
        />
        <div className="space-y-2 rounded border border-neutral-400 p-3">
          <label htmlFor="chave-llm" className="block font-medium">
            {textos.chaveLlm}
          </label>
          <p className="text-sm">{textos.chaveLlmAjuda}</p>
          <input
            id="chave-llm"
            type="password"
            autoComplete="off"
            className={CLASSE_CAMPO}
            value={chave}
            onChange={(e) => setChave(e.target.value)}
          />
          <button
            type="button"
            className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
            disabled={chave.trim() === ''}
            onClick={() => void salvarChave()}
          >
            {textos.testarESalvarChave}
          </button>
        </div>
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="font-semibold">{textos.grupos.transcricao}</legend>
        <CampoSelect
          id="modelo-transcricao"
          rotulo={textos.modeloTranscricao}
          valor={String(valores.transcription_model ?? 'small')}
          opcoes={['tiny', 'base', 'small', 'medium', 'large-v3']}
          onMudar={(v) => mudar('transcription_model', v)}
        />
        <div className="space-y-2 rounded border border-neutral-400 p-3">
          <p className="text-sm">{textos.downloadAjuda}</p>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={consentimento}
              onChange={(e) => setConsentimento(e.target.checked)}
            />
            {textos.consentimentoDownload}
          </label>
          <button
            type="button"
            className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
            disabled={!consentimento}
            onClick={() => void baixarModelo()}
          >
            {textos.baixarModelo}
          </button>
        </div>
        <CampoSelect
          id="idioma-transcricao"
          rotulo={textos.idiomaTranscricao}
          valor={String(valores.transcription_language ?? 'auto')}
          opcoes={[...IDIOMAS]}
          onMudar={(v) => mudar('transcription_language', v)}
        />
        <CampoSelect
          id="idioma-metadados"
          rotulo={textos.idiomaMetadados}
          valor={String(valores.metadata_language ?? 'auto')}
          opcoes={[...IDIOMAS]}
          onMudar={(v) => mudar('metadata_language', v)}
        />
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="font-semibold">{textos.grupos.publicacao}</legend>
        <CampoSelect
          id="fuso"
          rotulo={textos.fuso}
          valor={String(valores.timezone ?? 'America/Sao_Paulo')}
          opcoes={FUSOS_SUGERIDOS}
          onMudar={(v) => mudar('timezone', v)}
        />
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{textos.modoDeRevisao}</legend>
          {(['revisao', 'automatico'] as const).map((modo) => (
            <label key={modo} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="modo"
                value={modo}
                checked={valores.review_mode === modo}
                onChange={() => mudar('review_mode', modo)}
              />
              {textos.modos[modo]}
            </label>
          ))}
          <p className="text-sm">{textos.modoAjuda}</p>
        </fieldset>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{textos.visibilidadeYoutube}</legend>
          {(['private', 'unlisted', 'public'] as const).map((visibilidade) => (
            <label key={visibilidade} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="visibilidade-youtube"
                value={visibilidade}
                checked={valores.youtube_visibility === visibilidade}
                onChange={() => mudar('youtube_visibility', visibilidade)}
              />
              {textos.visibilidades[visibilidade]}
            </label>
          ))}
          <p className="text-sm">{textos.visibilidadeAjuda}</p>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={valores.start_with_windows === 'true' || valores.start_with_windows === true}
            onChange={(e) => mudar('start_with_windows', e.target.checked)}
          />
          {textos.iniciarComWindows}
        </label>
        <fieldset className="space-y-2">
          <legend className="font-semibold">{textos.etapasEdicao}</legend>
          <p className="text-sm">{textos.etapasEdicaoAjuda}</p>
          {(
            [
              ['silence_cut_enabled', textos.etapaCorte],
              ['reframe_enabled', textos.etapaReenquadramento],
              ['captions_enabled', textos.etapaLegendas],
              ['thumbnails_enabled', textos.etapaQuadros],
            ] as const
          ).map(([chave, rotulo]) => (
            <label key={chave} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={valores[chave] === true || valores[chave] === 'true'}
                onChange={(e) => mudar(chave, e.target.checked)}
              />
              {rotulo}
            </label>
          ))}
          <CampoTexto
            id="limiar-silencio"
            rotulo={textos.limiarSilencio}
            ajuda={textos.limiarSilencioAjuda}
            valor={String(valores.silence_threshold_db ?? '')}
            onMudar={(v) => mudar('silence_threshold_db', v)}
          />
          <CampoTexto
            id="duracao-silencio"
            rotulo={textos.duracaoSilencio}
            ajuda={textos.duracaoSilencioAjuda}
            valor={String(valores.silence_min_duration_s ?? '')}
            onMudar={(v) => mudar('silence_min_duration_s', v)}
          />
        </fieldset>
        <fieldset className="space-y-2">
          <legend className="font-semibold">{textos.limpeza}</legend>
          <p className="text-sm">{textos.limpezaAjuda}</p>
          {(
            [
              ['cleanup_enabled', textos.limpezaLigada],
              ['cleanup_raw_to_trash', textos.limpezaBrutoNaLixeira],
            ] as const
          ).map(([chave, rotulo]) => (
            <label key={chave} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={valores[chave] === true}
                onChange={(e) => mudar(chave, e.target.checked)}
              />
              {rotulo}
            </label>
          ))}
        </fieldset>
      </fieldset>

      <button
        type="button"
        className="rounded border border-neutral-400 px-4 py-2"
        onClick={() => void salvar()}
      >
        {textos.salvar}
      </button>
    </section>
  )
}

/** Liga/desliga como booleano; chave ausente continua ausente (não vira falso por engano). */
function booleanoDoMotor(valor: string | undefined): boolean | undefined {
  return valor === undefined ? undefined : valor === 'true' || valor === '1'
}

function paraFormulario(valores: Record<string, string>): Valores {
  return {
    ...valores,
    start_with_windows: valores.start_with_windows === 'true',
    silence_cut_enabled: booleanoDoMotor(valores.silence_cut_enabled),
    reframe_enabled: booleanoDoMotor(valores.reframe_enabled),
    captions_enabled: booleanoDoMotor(valores.captions_enabled),
    thumbnails_enabled: booleanoDoMotor(valores.thumbnails_enabled),
    cleanup_enabled: booleanoDoMotor(valores.cleanup_enabled),
    cleanup_raw_to_trash: booleanoDoMotor(valores.cleanup_raw_to_trash),
  }
}

function CampoTexto({
  id,
  rotulo,
  ajuda,
  valor,
  onMudar,
}: {
  id: string
  rotulo: string
  ajuda?: string
  valor: string
  onMudar: (valor: string) => void
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block font-medium">
        {rotulo}
      </label>
      {ajuda && <p className="text-sm">{ajuda}</p>}
      <input
        id={id}
        className={CLASSE_CAMPO}
        value={valor}
        onChange={(e) => onMudar(e.target.value)}
      />
    </div>
  )
}

function CampoSelect({
  id,
  rotulo,
  valor,
  opcoes,
  onMudar,
}: {
  id: string
  rotulo: string
  valor: string
  opcoes: readonly string[]
  onMudar: (valor: string) => void
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block font-medium">
        {rotulo}
      </label>
      <select
        id={id}
        className={CLASSE_CAMPO}
        value={valor}
        onChange={(e) => onMudar(e.target.value)}
      >
        {opcoes.map((opcao) => (
          <option key={opcao} value={opcao}>
            {TEXTOS.configuracoes.rotulosDeOpcao[opcao] ?? opcao}
          </option>
        ))}
      </select>
    </div>
  )
}
