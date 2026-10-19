// One hook per backend read. Features add theirs here, named after the resource.
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from './client';

/** Filters exposed by the shared inbox list endpoint. */
export type ConversationFilters = {
  page?: number;
  pageSize?: number;
  provider?: 'WHATSAPP' | 'INSTAGRAM' | 'MESSENGER';
  state?: 'OPEN' | 'ARCHIVED';
  unreadOnly?: boolean;
};

/** The page controls common to inbox history and conversation lists. */
export type PageFilters = Pick<ConversationFilters, 'page' | 'pageSize'>;

function inboxQuery({ page, pageSize, provider, state, unreadOnly }: ConversationFilters) {
  return {
    ...(page === undefined ? {} : { page }),
    ...(pageSize === undefined ? {} : { page_size: pageSize }),
    ...(provider === undefined ? {} : { provider }),
    ...(state === undefined ? {} : { state }),
    ...(unreadOnly === undefined ? {} : { unread_only: unreadOnly }),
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
  conversations: (filters: ConversationFilters = {}) => ['conversations', inboxQuery(filters)] as const,
  conversationMessages: (conversationId: string | undefined, filters: PageFilters = {}) => [
    'conversation-messages',
    conversationId,
    pageQuery(filters),
  ] as const,
  unreadConversations: ['conversations', 'unread'] as const,
};

/** The signed-in staff member (GET /api/v1/me). */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(api.GET('/api/v1/me')),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

/** One provider-neutral page for the inbox sidebar. */
export function useConversations(filters: ConversationFilters = {}) {
  const query = inboxQuery(filters);
  return useQuery({
    queryKey: queryKeys.conversations(filters),
    queryFn: () => unwrap(api.GET('/api/v1/conversations', { params: { query } })),
  });
}

/** The selected conversation's newest-first message history. */
export function useConversationMessages(conversationId: string | undefined, filters: PageFilters = {}) {
  const query = pageQuery(filters);
  return useQuery({
    queryKey: queryKeys.conversationMessages(conversationId, filters),
    enabled: Boolean(conversationId),
    queryFn: () => unwrap(api.GET('/api/v1/conversations/{conversation_id}/messages', {
      params: { path: { conversation_id: conversationId! }, query },
    })),
  });
}

/** The sidebar's server-authoritative count of conversations waiting to be read. */
export function useUnreadConversations() {
  return useQuery({
    queryKey: queryKeys.unreadConversations,
    queryFn: () => unwrap(api.GET('/api/v1/conversations/unread')),
  });
}
