// One hook per backend read. Features add theirs here, named after the resource.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, mayNotSee, type Schemas, unwrap } from './client';

/** Filters exposed by the shared inbox list endpoint. */
export type ConversationFilters = {
  page?: number;
  pageSize?: number;
  provider?: 'WHATSAPP' | 'INSTAGRAM' | 'MESSENGER';
  state?: 'OPEN' | 'ARCHIVED';
  unreadOnly?: boolean;
  /** Leads the list whatever the filters. */
  first?: string;
};

/** The page controls common to inbox history and conversation lists. */
export type PageFilters = Pick<ConversationFilters, 'page' | 'pageSize'>;
export type NotificationAttentionScope = 'TEAM' | 'MINE';
export type LeadSource = Schemas['LeadSourceEnum'];
/** The contact in `first` leads those found. */
export type ContactFilters = { q?: string; source?: LeadSource; page?: number; first?: string };

/** For what colleagues change while staff look at it. Without a connection a read fails at once, so
 * that staff are told, and it is read again when the connection is back. */
const live = { refetchInterval: 30_000, refetchOnWindowFocus: true, refetchOnReconnect: true, networkMode: 'always', retry: false } as const;

/** The rows before stay while another page or filter loads, unless staff may not see them any more. */
const keepShown = <Rows>(rows: Rows | undefined, read?: { state: { error: Error | null } }) => mayNotSee(read?.state.error) ? undefined : rows;

/** One page of a list and when it was read, because it stays on screen while the next one loads. */
const readNow = async <List extends object>(call: Promise<List>) => ({ ...await call, readAt: Date.now() });

function contactQuery({ q = '', source, page = 1, first }: ContactFilters) {
  return { q, page, page_size: 20, ...(source === undefined ? {} : { source }), ...(first === undefined ? {} : { first }) };
}

function inboxQuery({ page, pageSize, provider, state, unreadOnly, first }: ConversationFilters) {
  return {
    ...(page === undefined ? {} : { page }),
    ...(pageSize === undefined ? {} : { page_size: pageSize }),
    ...(provider === undefined ? {} : { provider }),
    ...(state === undefined ? {} : { state }),
    ...(unreadOnly === undefined ? {} : { unread_only: unreadOnly }),
    ...(first === undefined ? {} : { first }),
  };
}

function pageQuery({ page, pageSize }: PageFilters) {
  return {
    ...(page === undefined ? {} : { page }),
    ...(pageSize === undefined ? {} : { page_size: pageSize }),
  };
}

export const queryKeys = {
  me: ['me'] as const,
  messagingSession: ['messaging-session'] as const,
  agenda: ['agenda'] as const,
  googleConnection: ['google-connection'] as const,
  followUps: ['follow-ups'] as const,
  contacts: (filters: ContactFilters = {}) => ['contacts', contactQuery(filters)] as const,
  contactSearch: (q: string, page: number) => ['contacts', { q, page, page_size: 20 }] as const,
  ads: ['ad-campaigns'] as const,
  adMetrics: (start: string, end: string) => ['ad-metrics', { start, end }] as const,
  campaignSummary: (start: string, end: string) => ['campaign-summary', { start, end }] as const,
  board: ['journey-board'] as const,
  openTasks: ['follow-ups', { page_size: 200 }] as const,
  duplicates: (page: number) => ['duplicates', { page, page_size: 20 }] as const,
  contact: (contactId: string | undefined) => ['contact', contactId] as const,
  contactRecord: (contactId: string) => ['contact-record', contactId] as const,
  contactTasks: (contactId: string) => ['follow-ups', { contact: contactId, page_size: 200 }] as const,
  contactNotes: (contactId: string, page: number) => ['contact-notes', contactId, { page, page_size: 20 }] as const,
  cardHistory: (cardId: string) => ['card-history', cardId] as const,
  staff: ['staff'] as const,
  services: ['services'] as const,
  conversations: (filters: ConversationFilters = {}) => ['conversations', inboxQuery(filters)] as const,
  conversationMessages: (conversationId: string | undefined, filters: PageFilters = {}) => [
    'conversation-messages',
    conversationId,
    pageQuery(filters),
  ] as const,
  unreadConversations: ['conversations', 'unread'] as const,
  notificationAttention: (staffId: string | undefined, scope: NotificationAttentionScope = 'TEAM', page = 1, confirmation?: string | null) => [
    'notification-attention', staffId, { scope, page, page_size: 10 }, confirmation,
  ] as const,
};

export function useGoogleConnection() {
  return useQuery({ queryKey: queryKeys.googleConnection,
    queryFn: () => unwrap(api.GET('/api/v1/google-calendar/connection')), retry: false });
}

/** The signed-in staff member (GET /api/v1/me). */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(api.GET('/api/v1/me')),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

/** Messaging's privacy gate revalidates independently of the shell's cached profile. */
export function useMessagingSession() {
  return useQuery({
    queryKey: queryKeys.messagingSession,
    queryFn: async () => ({ ...await unwrap(api.GET('/api/v1/me')), confirmation: crypto.randomUUID() }),
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: true,
    refetchInterval: 10_000,
    retry: false,
  });
}

/** Attention and personal counts belong to the authenticated session, never a supplied owner. */
export function useNotificationAttention(staffId: string | undefined, scope: NotificationAttentionScope = 'TEAM', page = 1, confirmation?: string | null) {
  const client = useQueryClient();
  const coordinated = confirmation !== undefined;
  const key = queryKeys.notificationAttention(staffId, scope, page, confirmation);
  function requireConfirmedSession() {
    if (!coordinated) return;
    const session = client.getQueryState<Schemas['Me'] & { confirmation: string }>(queryKeys.messagingSession);
    if (!confirmation || session?.status !== 'success' || session.fetchStatus !== 'idle'
      || session.data?.id !== staffId || session.data?.confirmation !== confirmation) {
      throw new ApiError(401, 'session_unconfirmed', 'Não foi possível confirmar a sessão.');
    }
  }
  return useQuery({
    queryKey: key,
    enabled: Boolean(staffId) && (!coordinated || Boolean(confirmation)),
    queryFn: async () => {
      // Check synchronously: focus and invalidation can run before React applies enabled=false.
      requireConfirmedSession();
      const data = await unwrap(api.GET('/api/v1/messaging/attention', { params: { query: key[2] } }));
      requireConfirmedSession();
      return data;
    },
    retry: false,
    // A fresh session token drives these reads; independent focus/reconnect reads would race /me.
    refetchInterval: coordinated ? false : 10_000,
    refetchOnWindowFocus: !coordinated,
    refetchOnReconnect: !coordinated,
  });
}

/** Recover the existing task only; this command never resends its notification. */
export function useRecheckNotificationFollowUp() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => unwrap(api.POST('/api/v1/notification-jobs/{job_id}/follow-up', {
      params: { path: { job_id: jobId } }, body: {},
    })),
    retry: false,
    onSettled: () => Promise.all([
      client.invalidateQueries({ queryKey: ['notification-attention'] }),
      client.invalidateQueries({ queryKey: queryKeys.followUps }),
    ]),
  });
}

/** One page of the contact list, by name. Looks for colleagues' changes while it is open. */
export function useContacts(filters: ContactFilters = {}) {
  const key = queryKeys.contacts(filters);
  return useQuery({
    queryKey: key,
    queryFn: () => readNow(unwrap(api.GET('/api/v1/contacts', { params: { query: key[1] } }))),
    placeholderData: keepShown,
    ...live,
  });
}

/** Leads and what came of them by campaign, for the days from `start` to `end`. */
export function useCampaignSummary(start: string, end: string) {
  const key = queryKeys.campaignSummary(start, end);
  return useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/campaigns/summary', { params: { query: key[1] } })),
    ...live,
  });
}

/** The ad campaigns as Meta has them. Meta counts how often it is asked, so they are read again when
 * staff come back to the window, not on a clock. */
export function useAds() {
  return useQuery({
    queryKey: queryKeys.ads,
    queryFn: () => unwrap(api.GET('/api/v1/campaigns/ads')),
    staleTime: 60_000,
    refetchOnWindowFocus: true,
    networkMode: 'always',
    retry: false,
  });
}

/** What the ad campaigns spent and did from `start` to `end`. Meta counts again every 15 minutes. */
export function useAdMetrics(start: string, end: string) {
  const client = useQueryClient();
  const key = queryKeys.adMetrics(start, end);
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const metrics = await readNow(unwrap(api.GET('/api/v1/campaigns/ads/metrics', { params: { query: key[1] } })));
      // With them, people who came from a campaign that is new here were put under its name.
      void client.invalidateQueries({ queryKey: queryKeys.campaignSummary(start, end) });
      return metrics;
    },
    staleTime: 5 * 60_000,
    refetchInterval: 15 * 60_000,
    refetchOnWindowFocus: true,
    networkMode: 'always',
    retry: false,
  });
}

/** Everyone in the journey, in the order of the board. */
export function useBoard() {
  return useQuery({ queryKey: queryKeys.board, queryFn: () => unwrap(api.GET('/api/v1/journey/board')), ...live });
}

/** The open tasks of everyone, by due date, so the late ones come first. */
export function useOpenTasks() {
  return useQuery({
    queryKey: queryKeys.openTasks,
    queryFn: () => unwrap(api.GET('/api/v1/follow-ups', { params: { query: queryKeys.openTasks[1] } })),
    ...live,
  });
}

/** One page of the pairs of contacts that may be one person, newest first. */
export function useDuplicates(page: number) {
  const key = queryKeys.duplicates(page);
  return useQuery({
    queryKey: key,
    queryFn: () => readNow(unwrap(api.GET('/api/v1/duplicates', { params: { query: key[1] } }))),
    placeholderData: keepShown,
    ...live,
  });
}

/** One person on every page: details, journey, appointments and conversations. */
export function useContactRecord(contactId: string) {
  return useQuery({
    queryKey: queryKeys.contactRecord(contactId),
    queryFn: () => unwrap(api.GET('/api/v1/contacts/{contact_id}/record', { params: { path: { contact_id: contactId } } })),
    ...live,
  });
}

/** A contact's open tasks, by due date. */
export function useContactTasks(contactId: string) {
  const key = queryKeys.contactTasks(contactId);
  return useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/follow-ups', { params: { query: key[1] } })),
    ...live,
  });
}

/** One page of a contact's notes, newest first. */
export function useContactNotes(contactId: string, page: number) {
  const key = queryKeys.contactNotes(contactId, page);
  return useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/contacts/{contact_id}/notes', { params: { path: { contact_id: contactId }, query: key[2] } })),
    placeholderData: keepShown,
    ...live,
  });
}

/** Every step of a contact in the journey, newest first. */
export function useCardHistory(cardId: string) {
  return useQuery({
    queryKey: queryKeys.cardHistory(cardId),
    queryFn: () => unwrap(api.GET('/api/v1/journey/cards/{card_id}/history', { params: { path: { card_id: cardId } } })),
    ...live,
  });
}

/** Who can look after a contact or a task. */
export function useStaff() {
  return useQuery({ queryKey: queryKeys.staff, queryFn: () => unwrap(api.GET('/api/v1/staff')), networkMode: 'always', retry: false });
}

/** One contact as they are now, or whoever stayed after a merge. Not kept: a list may know a newer
 * name when it is asked for again. */
export function useContact(contactId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.contact(contactId),
    queryFn: () => unwrap(api.GET('/api/v1/contacts/{contact_id}', { params: { path: { contact_id: contactId! } } })),
    enabled: Boolean(contactId),
    gcTime: 0,
    ...live,
  });
}

/** What the clinic offers: a contact's interest, or what is booked. */
export function useServices() {
  return useQuery({ queryKey: queryKeys.services, queryFn: () => unwrap(api.GET('/api/v1/services')), networkMode: 'always', retry: false });
}

/** Eligible contacts for explicit inbox association, using the existing staff API. */
export function useContactSearch(query = '', page = 1) {
  const key = queryKeys.contactSearch(query, page);
  return useQuery({
    queryKey: key,
    // Contactos can show the same answer.
    queryFn: () => readNow(unwrap(api.GET('/api/v1/contacts', { params: { query: key[1] } }))),
    retry: false,
  });
}
export function useAgendaOptions() {
  return useQuery({ queryKey: [...queryKeys.agenda, 'options'], queryFn: () => unwrap(api.GET('/api/v1/agenda/options')), retry: false });
}
export function useAppointments(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'appointments', start, end], queryFn: () => unwrap(api.GET('/api/v1/appointments', { params: { query: { start, end } } })), ...live });
}
export function useReconciliationInventory(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'reconciliation', start, end], queryFn: () => unwrap(api.GET('/api/v1/appointments/reconciliation', { params: { query: { start, end } } })), retry: false });
}
export function usePersonalReconciliationInventory(start: string, end: string, enabled: boolean) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'personal-reconciliation', start, end], queryFn: () => unwrap(api.GET('/api/v1/appointments/reconciliation/personal', { params: { query: { start, end } } })), enabled, retry: false });
}
export function useExternalEvents(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'external', start, end], queryFn: async () => {
    const call = await api.GET('/api/v1/calendar-events', { params: { query: { start, end } } });
    return { events: await unwrap(Promise.resolve(call)), clinicAuthorizationRequired: call.response.headers.get('X-Clinic-Calendar-Status') === 'authorization_required', clinicUnavailable: call.response.headers.get('X-Clinic-Calendar-Status') === 'unavailable', personalReconnectRequired: call.response.headers.get('X-Personal-Calendar-Status') === 'reconnect_required', personalUnavailable: call.response.headers.get('X-Personal-Calendar-Status') === 'unavailable' };
  }, retry: false });
}

/** One provider-neutral page for the inbox sidebar. */
export function useConversations(filters: ConversationFilters = {}) {
  const query = inboxQuery(filters);
  return useQuery({
    queryKey: queryKeys.conversations(filters),
    queryFn: () => unwrap(api.GET('/api/v1/conversations', { params: { query } })),
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
}

/** The selected conversation's newest-first message history. */
export function useConversationMessages(conversationId: string | undefined, filters: PageFilters = {}) {
  const query = pageQuery(filters);
  return useQuery({
    queryKey: queryKeys.conversationMessages(conversationId, filters),
    enabled: Boolean(conversationId),
    queryFn: () => unwrap(api.GET('/api/v1/conversations/{conversation_id}/messages', { params: { path: { conversation_id: conversationId! }, query } })),
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
}

/** The sidebar's server-authoritative count of conversations waiting to be read. */
export function useUnreadConversations() {
  return useQuery({
    queryKey: queryKeys.unreadConversations,
    queryFn: () => unwrap(api.GET('/api/v1/conversations/unread')),
    refetchInterval: 10_000,
    retry: false,
    refetchOnWindowFocus: true,
  });
}

export type SendMessageInput = {
  conversationId: string;
  body: string;
  clientRequestKey: string;
};

/** Sends one reply through the provider-neutral message endpoint. */
export function useSendMessage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, body, clientRequestKey }: SendMessageInput) => unwrap(api.POST(
      '/api/v1/conversations/{conversation_id}/messages',
      { params: { path: { conversation_id: conversationId } }, body: { body, client_request_key: clientRequestKey } },
    )),
    retry: false,
    onSuccess: (_message, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversationMessages(variables.conversationId) });
      void queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
  });
}

/** Records the unread revision observed when staff opened a conversation. */
export function useMarkConversationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, unreadRevision }: { conversationId: string; unreadRevision: number }) => unwrap(api.POST(
      '/api/v1/conversations/{conversation_id}/read',
      { params: { path: { conversation_id: conversationId } }, body: { unread_revision: unreadRevision } },
    )),
    onSuccess: (_conversation, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations() });
      void queryClient.invalidateQueries({ queryKey: queryKeys.unreadConversations });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversationMessages(variables.conversationId) });
    },
    onError: (_error, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations() });
      void queryClient.invalidateQueries({ queryKey: queryKeys.unreadConversations });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversationMessages(variables.conversationId) });
    },
  });
}

type AssignmentInput = {
  conversationId: string;
  assignmentVersion: number;
};

function replaceAssignedConversation(
  queryClient: ReturnType<typeof useQueryClient>,
  conversation: Schemas['Conversation'],
) {
  queryClient.setQueriesData<Schemas['PaginatedConversationList']>(
    {
      queryKey: ['conversations'],
      predicate: (query) => query.queryKey[1] !== 'unread',
    },
    (page) => page && {
      ...page,
      results: page.results.map((item) => item.id === conversation.id ? conversation : item),
    },
  );
}

function refreshConversationAssignment(queryClient: ReturnType<typeof useQueryClient>) {
  return queryClient.invalidateQueries({ queryKey: ['conversations'] });
}

/** Claims an unassigned conversation for the signed-in staff member. */
export function useClaimConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, assignmentVersion }: AssignmentInput) => unwrap(api.POST(
      '/api/v1/conversations/{conversation_id}/claim',
      { params: { path: { conversation_id: conversationId } }, body: { assignment_version: assignmentVersion } },
    )),
    onSuccess: async (conversation) => {
      replaceAssignedConversation(queryClient, conversation);
      await refreshConversationAssignment(queryClient);
    },
  });
}

/** Releases the signed-in staff member's current conversation assignment. */
export function useReleaseConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, assignmentVersion }: AssignmentInput) => unwrap(api.POST(
      '/api/v1/conversations/{conversation_id}/release',
      { params: { path: { conversation_id: conversationId } }, body: { assignment_version: assignmentVersion } },
    )),
    onSuccess: async (conversation) => {
      replaceAssignedConversation(queryClient, conversation);
      await refreshConversationAssignment(queryClient);
    },
  });
}

type IdentityVersionInput = { identityId: string; version: number };

function refreshIdentityLink(queryClient: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: ['conversations'] }),
    queryClient.invalidateQueries({ queryKey: ['conversation-messages'] }),
  ]);
}

/** Links one channel identity using the version observed in the inbox. */
export function useLinkIdentity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ identityId, version, contactId }: IdentityVersionInput & { contactId: string }) => unwrap(api.POST(
      '/api/v1/channel-identities/{identity_id}/link',
      { params: { path: { identity_id: identityId } }, body: { contact: contactId, version } },
    )),
    retry: false,
    onSettled: () => refreshIdentityLink(queryClient),
  });
}

/** Unlinks one identity without deleting its conversation or messages. */
export function useUnlinkIdentity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ identityId, version }: IdentityVersionInput) => unwrap(api.POST(
      '/api/v1/channel-identities/{identity_id}/unlink',
      { params: { path: { identity_id: identityId } }, body: { version } },
    )),
    retry: false,
    onSettled: () => refreshIdentityLink(queryClient),
  });
}

export type HandleAppointmentReplyInput = { messageId: string; appointmentId: string } & (
  | { reply: 'CONFIRMED'; followUpOwner?: never; followUpDueAt?: never }
  | { reply: 'CHANGE_REQUEST' | 'CANCEL_REQUEST'; followUpOwner: string; followUpDueAt: string }
);

/** Records explicit staff classification and required task details in one server transaction. */
export function useHandleAppointmentReply() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: HandleAppointmentReplyInput) => unwrap(api.POST(
      '/api/v1/messages/{message_id}/classify',
      {
        params: { path: { message_id: input.messageId } },
        body: input.reply === 'CONFIRMED'
          ? { appointment: input.appointmentId, reply: input.reply }
          : { appointment: input.appointmentId, reply: input.reply, follow_up_owner: input.followUpOwner, follow_up_due_at: input.followUpDueAt },
      },
    )),
    retry: false,
    onSettled: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ['conversations'] }),
      queryClient.invalidateQueries({ queryKey: ['conversation-messages'] }),
      queryClient.invalidateQueries({ queryKey: queryKeys.followUps }),
    ]),
  });
}
