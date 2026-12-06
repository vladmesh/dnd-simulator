import { useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router"
import { useTranslation } from "react-i18next"
import { Loader2 } from "lucide-react"
import { WorldPicker } from "./WorldPicker"
import { CharacterForm } from "./CharacterForm"
import { SessionConnect } from "./SessionConnect"
import { LanguageToggle } from "./LanguageToggle"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { useMasterAccess } from "@/hooks/useMasterAccess"
import { api } from "@/transport/apiClient"

type Step = "pick-world" | "create-character"

/** New game setup: pick a world, then create a character. A public demo skips the picker for its first world. */
export function SetupScreen() {
  const navigate = useNavigate()
  const { t, i18n } = useTranslation(["setup", "common"])
  const masterAccess = useMasterAccess()
  const publicDemo = masterAccess === "closed"
  const [step, setStep] = useState<Step>("pick-world")
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  // One session per visit: a re-run of the effect (language change, StrictMode) must not start another.
  const demoStarted = useRef(false)

  useEffect(() => {
    if (!publicDemo || demoStarted.current) return
    demoStarted.current = true
    const lang = i18n.language
    api.master
      .getWorlds(lang)
      .then((worlds) => {
        if (worlds.length === 0) throw new Error("No playable world")
        return api.player.createSession({ world_name: worlds[0].id, lang })
      })
      .then((res) => {
        setSessionId(res.session_id)
        setStep("create-character")
      })
      .catch(() => setStartError(t("setup:create_session_error")))
  }, [publicDemo, i18n.language, t])

  const goToGame = (sid: string, playerId?: string) => {
    if (playerId) {
      localStorage.setItem(`player_id:${sid}`, playerId)
    }
    navigate(`/play/${sid}`)
  }

  return (
    <div className="dark mx-auto min-h-screen max-w-2xl bg-background px-4 py-8 text-foreground">
      <div className="mb-8 flex items-center justify-center gap-4">
        <h1 className="text-3xl font-bold">{t("common:app_title")}</h1>
        {(step === "pick-world" || publicDemo) && <LanguageToggle />}
      </div>

      {step === "pick-world" && publicDemo && (
        startError ? (
          <div className="py-8 text-center text-sm text-destructive">{startError}</div>
        ) : (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="size-6 animate-spin text-muted-foreground" />
          </div>
        )
      )}

      {step === "pick-world" && !publicDemo && (
        <>
          <h2 className="mb-4 text-lg font-medium">{t("setup:choose_world")}</h2>
          {masterAccess === "open" ? (
            <WorldPicker
              onWorldSelected={(sid) => {
                setSessionId(sid)
                setStep("create-character")
              }}
            />
          ) : (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="size-6 animate-spin text-muted-foreground" />
            </div>
          )}

          <div className="mt-8">
            <Card>
              <CardHeader>
                <CardTitle>{t("setup:join_existing")}</CardTitle>
              </CardHeader>
              <CardContent>
                <SessionConnect onConnect={goToGame} />
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {step === "create-character" && sessionId && (
        <>
          <h2 className="mb-4 text-lg font-medium">{t("setup:create_character")}</h2>
          <Card>
            <CardContent className="pt-4">
              <CharacterForm sessionId={sessionId} onCreated={(playerId) => goToGame(sessionId, playerId)} />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}
