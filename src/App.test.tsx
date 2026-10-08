import { render, screen, within } from '@testing-library/react';
import { act } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import App from './App';

describe('application shell', () => {
  afterEach(() => {
    window.location.hash = '';
  });

  it('renders the dashboard as the main page', () => {
    render(<App />);

    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Uma visão de cada cuidado.',
      }),
    ).toBeInTheDocument();
  });

  it('opens the selected destination from the primary navigation', async () => {
    const { container } = render(<App />);
    const primaryNavigation = container.querySelector<HTMLElement>(
      '.sidebar .navigation',
    );

    if (!primaryNavigation) {
      throw new Error('Primary navigation was not rendered.');
    }

    await act(async () => {
      within(primaryNavigation).getByRole('link', { name: 'Agenda' }).click();
    });

    expect(
      screen.getByRole('heading', { level: 1, name: 'Agenda' }),
    ).toBeInTheDocument();
  });

  it('provides a mobile navigation with all six destinations', () => {
    const { container } = render(<App />);
    const mobileNavigation =
      container.querySelector<HTMLElement>('.mobile-nav');

    if (!mobileNavigation) {
      throw new Error('Mobile navigation was not rendered.');
    }

    expect(within(mobileNavigation).getAllByRole('link')).toHaveLength(6);
  });
});
