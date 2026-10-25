import { api, unwrap } from './client';

export const startGoogleOAuth = () => unwrap(api.POST('/api/v1/google-calendar/oauth/start'));
