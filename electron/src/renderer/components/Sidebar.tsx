import { useEffect, useState } from 'react'
import type { Page } from '../App'
import FluentIcon from './FluentIcon'
import { useI18n } from '../i18n'

interface Props {
  page: Page
  onNavigate: (p: Page) => void
  wallpaperActive: boolean
  wallpaperStarting: boolean
  onToggleWallpaper: () => void
}

// Pages, plus Wallpaper: a full interaction mode that is switched on and off rather than navigated to.
// Render lives in the chat header and backend diagnostics in Settings.
type NavItem =
  | { kind: 'page'; page: Page; label: string; icon: 'Edit' | 'Setting' | 'Movie' | 'PuzzlePiece' }
  | { kind: 'toggle'; label: string; icon: 'Tiles'; active: boolean; starting: boolean; onClick: () => void }

function CollapseGlyph({ collapsed }: { collapsed: boolean }) {
  return <span className={`nav-collapse-glyph ${collapsed ? 'collapsed' : 'expanded'}`} />
}

export default function Sidebar({ page, onNavigate, wallpaperActive, wallpaperStarting, onToggleWallpaper }: Props) {
  const { t } = useI18n()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('amadeus.sidebar.collapsed') === '1')

  useEffect(() => {
    localStorage.setItem('amadeus.sidebar.collapsed', collapsed ? '1' : '0')
  }, [collapsed])

  const isActive = (p: Page) => page === p

  const topItems: NavItem[] = [
    { kind: 'page', page: 'chat', label: 'Chat', icon: 'Edit' },
    { kind: 'toggle', label: 'Wallpaper', icon: 'Tiles', active: wallpaperActive, starting: wallpaperStarting, onClick: onToggleWallpaper },
    { kind: 'page', page: 'vn', label: 'VN Player', icon: 'Movie' },
    { kind: 'page', page: 'plugins', label: 'Plugins', icon: 'PuzzlePiece' },
  ]

  const bottomItems: NavItem[] = [
    { kind: 'page', page: 'settings', label: 'Settings', icon: 'Setting' },
  ]

  const renderItem = (item: NavItem) => {
    if (item.kind === 'page') {
      const active = isActive(item.page)
      return (
        <button
          key={item.page}
          onClick={() => onNavigate(item.page)}
          title={collapsed ? t(item.label) : undefined}
          className="sidebar-item"
          data-active={active || undefined}
          aria-current={active ? 'page' : undefined}
        >
          <FluentIcon name={item.icon} size={16} />
          {!collapsed && <span>{t(item.label)}</span>}
        </button>
      )
    }
    // Wallpaper is switched on and off. Its state is a status mark, never the
    // current-page highlight, so only one item ever reads as "where you are".
    const state = item.active ? (item.starting ? 'starting' : 'running') : undefined
    const stateLabel = state === 'starting' ? t('Starting') : state === 'running' ? t('Running') : ''
    const hint = state === 'starting'
      ? t('Starting wallpaper. The first start may take a few minutes to install its components.')
      : collapsed ? [t(item.label), stateLabel].filter(Boolean).join(' · ') : undefined
    return (
      <button
        key={item.label}
        onClick={item.onClick}
        title={hint}
        className="sidebar-item"
        data-state={state}
        aria-pressed={item.active}
      >
        <FluentIcon name={item.icon} size={16} />
        {!collapsed && <span>{t(item.label)}</span>}
        {state && <span className="sidebar-item-status">{collapsed ? null : stateLabel}</span>}
      </button>
    )
  }

  return (
    <nav className="sidebar" data-collapsed={collapsed || undefined}>
      <div className="sidebar-header">
        <button
          onClick={() => setCollapsed(v => !v)}
          title={t(collapsed ? 'Expand navigation' : 'Collapse navigation')}
          className="icon-button"
        >
          <CollapseGlyph collapsed={collapsed} />
        </button>
      </div>

      <div className="flex-1">
        {topItems.map(renderItem)}
      </div>

      <div className="sidebar-footer">
        {bottomItems.map(renderItem)}
      </div>
    </nav>
  )
}
