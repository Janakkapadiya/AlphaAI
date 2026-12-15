import { createSlice, type PayloadAction } from '@reduxjs/toolkit'
import type { BackendUser, SessionUser } from '../lib/api'

/**
 * The backend's user:
 *  - BackendUser after POST /auth/login (full MongoDB user)
 *  - SessionUser after GET /me (what the Redis session stores)
 *  - null when signed out
 */
export type UserData = BackendUser | SessionUser | null

interface UserState {
  userData: UserData
}

const initialState: UserState = {
  userData: null,
}

const userSlice = createSlice({
  name: 'user',
  initialState,
  reducers: {
    // setUserdata: (state, action) => { state.userData = action.payload }
    setUserdata: (state, action: PayloadAction<UserData>) => {
      state.userData = action.payload
    },
  },
})

export const { setUserdata } = userSlice.actions
export default userSlice.reducer
