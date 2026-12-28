// Messaging API client and React Query hooks (TEE-57, R-ARCH-API).
import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, unwrap, type Schemas } from './client';
import type { paths } from './schema';
import { queryKeys } from './queries';

async function refreshMessaging(queryClient: QueryClient) {
  await queryClient.cancelQueries({ queryKey: messagingKeys.all });
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: messagingKeys.all }),
    queryClient.invalidateQueries({ queryKey: ['conversations'] }),
    queryClient.invalidateQueries({ queryKey: ['conversation-messages'] }),
  ]);
}

export type ConversationListFilters = NonNullable<
  paths['/api/v1/conversations']['get']['parameters']['query']
>;
export type Provider = NonNullable<ConversationListFilters['provider']>;
export type Conversation = Schemas['Conversation'];
export type Message = Schemas['Message'];
export type ChannelIdentity = Schemas['Identity'];
export type AppointmentReply = Schemas['AppointmentReplyEnum'];
export type PageQuery = { page?: number; page_size?: number };

export const messagingKeys = {
  all: ['messaging'] as const,
  conversations: (filters: ConversationListFilters = {}) =>
    [...messagingKeys.all, 'conversations', filters] as const,
  unread: queryKeys.unreadConversations,
  messages: (conversationId: string, page?: PageQuery) =>
    [...messagingKeys.all, 'messages', conversationId, page ?? {}] as const,
  reviewIdentities: (page?: PageQuery) =>
    [...messagingKeys.all, 'review-identities', page ?? {}] as const,
};

export function listConversations(filters: ConversationListFilters = {}) {
  return unwrap(
    api.GET('/api/v1/conversations', {
      params: { query: filters },
    }),
  );
}

export function getUnreadCount() {
  return unwrap(api.GET('/api/v1/conversations/unread'));
}

export function listConversationMessages(conversationId: string, page?: PageQuery) {
  return unwrap(
    api.GET('/api/v1/conversations/{conversation_id}/messages', {
      params: {
        path: { conversation_id: conversationId },
        query: page,
      },
    }),
  );
}

export function sendConversationMessage(
  conversationId: string,
  payload: Schemas['SendRequest'],
) {
  return unwrap(
    api.POST('/api/v1/conversations/{conversation_id}/messages', {
      params: { path: { conversation_id: conversationId } },
      body: payload,
    }),
  );
}

export function markConversationRead(conversationId: string, payload: Schemas['MarkReadRequest']) {
  return unwrap(
    api.POST('/api/v1/conversations/{conversation_id}/read', {
      params: { path: { conversation_id: conversationId } },
      body: payload,
    }),
  );
}

export function listIdentitiesToReview(page?: PageQuery) {
  return unwrap(
    api.GET('/api/v1/channel-identities/review', {
      params: { query: page },
    }),
  );
}

export function linkChannelIdentity(
  identityId: string,
  payload: Schemas['LinkRequest'],
) {
  return unwrap(
    api.POST('/api/v1/channel-identities/{identity_id}/link', {
      params: { path: { identity_id: identityId } },
      body: payload,
    }),
  );
}

export function unlinkChannelIdentity(
  identityId: string,
  payload: Schemas['VersionedRequest'],
) {
  return unwrap(
    api.POST('/api/v1/channel-identities/{identity_id}/unlink', {
      params: { path: { identity_id: identityId } },
      body: payload,
    }),
  );
}

export function classifyMessageReply(
  messageId: string,
  payload: Schemas['ClassifyRequest'],
) {
  return unwrap(
    api.POST('/api/v1/messages/{message_id}/classify', {
      params: { path: { message_id: messageId } },
      body: payload,
    }),
  );
}

export function useConversations(filters: ConversationListFilters = {}) {
  return useQuery({
    queryKey: messagingKeys.conversations(filters),
    queryFn: () => listConversations(filters),
    retry: false,
  });
}

export const UNREAD_POLL_MS = 10_000;

export function useUnreadCount(refetchInterval: number | false = UNREAD_POLL_MS) {
  return useQuery({
    queryKey: messagingKeys.unread,
    queryFn: getUnreadCount,
    refetchInterval,
    retry: false,
  });
}

export function useIdentitiesToReview(page?: PageQuery) {
  return useQuery({
    queryKey: messagingKeys.reviewIdentities(page),
    queryFn: () => listIdentitiesToReview(page),
    retry: false,
  });
}

export function useConversationMessages(conversationId: string | null, page?: PageQuery) {
  return useQuery({
    queryKey: messagingKeys.messages(conversationId ?? '', page),
    queryFn: () => listConversationMessages(conversationId!, page),
    enabled: Boolean(conversationId),
    retry: false,
  });
}

export function useSendMessage(conversationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Schemas['SendRequest']) =>
      sendConversationMessage(conversationId, payload),
    onSuccess: () => {
      void refreshMessaging(queryClient);
    },
  });
}

export function useMarkConversationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ conversationId, unreadRevision }: { conversationId: string; unreadRevision: number }) =>
      markConversationRead(conversationId, { unread_revision: unreadRevision }),
    onSuccess: () => {
      void refreshMessaging(queryClient);
    },
  });
}

export function useLinkIdentity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ identityId, payload }: { identityId: string; payload: Schemas['LinkRequest'] }) =>
      linkChannelIdentity(identityId, payload),
    onSuccess: () => {
      void refreshMessaging(queryClient);
    },
  });
}

export function useUnlinkIdentity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      identityId,
      payload,
    }: {
      identityId: string;
      payload: Schemas['VersionedRequest'];
    }) => unlinkChannelIdentity(identityId, payload),
    onSuccess: () => {
      void refreshMessaging(queryClient);
    },
  });
}

export function useClassifyReply() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      messageId,
      payload,
    }: {
      messageId: string;
      payload: Schemas['ClassifyRequest'];
    }) => classifyMessageReply(messageId, payload),
    onSuccess: () => {
      void refreshMessaging(queryClient);
    },
  });
}
