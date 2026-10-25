import { api, unwrap } from './client';
import type { Schemas } from './client';

export const startGoogleOAuth = () => unwrap(api.POST('/api/v1/google-calendar/oauth/start'));
export const googleCalendarChoices = () => unwrap(api.GET('/api/v1/google-calendar/calendars'));
export const saveGoogleCalendarSelection = (calendar_ids: string[]) =>
  unwrap(api.PUT('/api/v1/google-calendar/calendars/selection', { body: { calendar_ids } as Schemas['GoogleCalendarSelectionRequest'] }));
