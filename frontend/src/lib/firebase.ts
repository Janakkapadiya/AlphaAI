import { initializeApp } from 'firebase/app'
import { getAuth, GoogleAuthProvider, type Auth } from 'firebase/auth'

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
}

const ENV_NAMES: Record<keyof typeof config, string> = {
  apiKey: 'VITE_FIREBASE_API_KEY',
  authDomain: 'VITE_FIREBASE_AUTH_DOMAIN',
  projectId: 'VITE_FIREBASE_PROJECT_ID',
  appId: 'VITE_FIREBASE_APP_ID',
}

/** Env vars that are still empty; the app shows a setup screen until this is []. */
export const missingFirebaseEnv = (Object.keys(config) as (keyof typeof config)[])
  .filter((key) => !config[key])
  .map((key) => ENV_NAMES[key])

let auth: Auth | null = null

/**
 * Created on first use rather than at import time: getAuth() throws on an
 * empty API key, and we want to show the setup screen instead of crashing.
 */
export function getFirebaseAuth(): Auth {
  if (!auth) {
    auth = getAuth(initializeApp(config))
  }
  return auth
}

export const googleProvider = new GoogleAuthProvider()
