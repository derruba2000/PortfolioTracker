"""
Portfolio Tracker application entry point.

All tab UI and callbacks live in portfolio_management/tabs/.
This module wires cross-tab callbacks and launches the app.
"""
from __future__ import annotations

import argparse
import base64
import sys
from collections.abc import Sequence
from pathlib import Path

import gradio as gr

from portfolio_management.config import load_settings
from portfolio_management.db.init_db import initialize_database
from portfolio_management.tabs.accounts import (
    account_edit_choices_for_mode,
    accounts_for_mode,
    broker_dropdown_choices,
    build_accounts_tab,
    create_account_callback,
)
from portfolio_management.tabs.alerts import build_alerts_tab
from portfolio_management.tabs.brokers import build_brokers_tab
from portfolio_management.tabs.dashboard import (
    build_dashboard_tab,
    dashboard_portfolio_scope_changed,
    dashboard_position_account_changed,
    dashboard_position_portfolio_changed,
    dashboard_positions_and_charts,
    dashboard_scope_changed,
    market_data_asset_type_changed,
    refresh_dashboard,
    refresh_market_data_tiles,
)
from portfolio_management.tabs.data_entry import build_data_entry_tab, data_entry_mode_changed
from portfolio_management.tabs.export import build_export_tab, _export_scope_changed
from portfolio_management.tabs.orders import build_orders_tab, refresh_orders_for_mode
from portfolio_management.tabs.performance import build_performance_tab, refresh_performance_for_mode
from portfolio_management.tabs.portfolios import (
    build_portfolios_tab,
    portfolios_mode_changed,
    save_portfolio_callback,
)
from portfolio_management.tabs.rebalance import build_rebalance_tab, _rebalance_mode_changed
from portfolio_management.tabs.settings import build_settings_tab
from portfolio_management.tabs.securities import build_securities_tab
from portfolio_management.tabs.tax import build_tax_tab, _refresh_tax_report
from portfolio_management.services.analysis_filters import APP_ACCOUNT_MODE_CHOICES
from portfolio_management.services.analytics import LIVE_MODE
from portfolio_management.services.accounts import (
    account_choices,
    default_account_choice,
    default_portfolio_choice,
)


APP_THEME_CSS = """
:root,
.theme-soft {
    --tracker-accent: #10b981;
    --tracker-accent-hover: #059669;
    --tracker-accent-text: #ffffff;
    --tracker-surface: #0f172a;
    --tracker-panel: #1e293b;
    --tracker-tab-bg: #1e293b;
    --tracker-tab-hover-bg: #334155;
    --tracker-border: #475569;
    --tracker-text: #f8fafc;
    --tracker-text-muted: #e2e8f0;
}
.theme-base {
    --tracker-accent: #2563eb;
    --tracker-accent-hover: #1d4ed8;
    --tracker-accent-text: #ffffff;
    --tracker-surface: #111827;
    --tracker-panel: #1f2937;
    --tracker-tab-bg: #1f2937;
    --tracker-tab-hover-bg: #374151;
    --tracker-border: #4b5563;
    --tracker-text: #f8fafc;
    --tracker-text-muted: #e2e8f0;
}
.theme-monochrome {
    --tracker-accent: #e5e7eb;
    --tracker-accent-hover: #f3f4f6;
    --tracker-accent-text: #111827;
    --tracker-surface: #121212;
    --tracker-panel: #1e1e1e;
    --tracker-tab-bg: #1e1e1e;
    --tracker-tab-hover-bg: #2e2e2e;
    --tracker-border: #525252;
    --tracker-text: #f8fafc;
    --tracker-text-muted: #e2e8f0;
}
.theme-glass {
    --tracker-accent: #8b5cf6;
    --tracker-accent-hover: #7c3aed;
    --tracker-accent-text: #ffffff;
    --tracker-surface: #131126;
    --tracker-panel: #1e1b38;
    --tracker-tab-bg: #1e1b38;
    --tracker-tab-hover-bg: #312c56;
    --tracker-border: #4c467a;
    --tracker-text: #f8fafc;
    --tracker-text-muted: #e2e8f0;
}
.theme-ocean {
    --tracker-accent: #0891b2;
    --tracker-accent-hover: #0e7490;
    --tracker-accent-text: #ffffff;
    --tracker-surface: #0b1926;
    --tracker-panel: #12283d;
    --tracker-tab-bg: #12283d;
    --tracker-tab-hover-bg: #1d3c59;
    --tracker-border: #335c81;
    --tracker-text: #f8fafc;
    --tracker-text-muted: #e2e8f0;
}

:root,
.theme-soft,
.theme-base,
.theme-monochrome,
.theme-glass,
.theme-ocean {
    --body-background-fill: var(--tracker-surface);
    --body-text-color: var(--tracker-text);
    --body-text-color-subdued: var(--tracker-text-muted);
    --block-background-fill: var(--tracker-panel);
    --panel-background-fill: var(--tracker-panel);
    --border-color-primary: var(--tracker-border);
}

body, body .gradio-container {
    background: var(--tracker-surface) !important;
    color: var(--tracker-text) !important;
}
body .gradio-container h1,
body .gradio-container h2,
body .gradio-container h3,
body .gradio-container h4,
body .gradio-container .prose,
body .gradio-container label,
body .gradio-container span[data-testid="block-info"] {
    color: var(--tracker-text) !important;
}
body .gradio-container span[data-testid="block-info"],
body .gradio-container .prose p {
    color: var(--tracker-text-muted) !important;
}

body .gradio-container .tab-nav,
body .gradio-container [role="tablist"] {
    background: var(--tracker-panel) !important;
    border-bottom: 1px solid var(--tracker-border) !important;
    border-radius: 8px 8px 0 0;
    padding: 6px 6px 0 6px !important;
    gap: 4px !important;
}
body .gradio-container .tab-nav button,
body .gradio-container [role="tablist"] button[role="tab"] {
    color: var(--tracker-text-muted) !important;
    background: var(--tracker-tab-bg) !important;
    border: 1px solid transparent !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 6px 6px 0 0 !important;
    font-weight: 500 !important;
    padding: 8px 14px !important;
}
body .gradio-container .tab-nav button:hover,
body .gradio-container [role="tablist"] button[role="tab"]:hover {
    color: var(--tracker-text) !important;
    background: var(--tracker-tab-hover-bg) !important;
}
body .gradio-container .tab-nav button.selected,
body .gradio-container [role="tablist"] button[role="tab"][aria-selected="true"] {
    color: var(--tracker-accent-text) !important;
    background: var(--tracker-accent) !important;
    border-color: var(--tracker-accent) !important;
    font-weight: 700 !important;
}

body .gradio-container button.primary {
    background: var(--tracker-accent) !important;
    border-color: var(--tracker-accent) !important;
    color: var(--tracker-accent-text) !important;
}
body .gradio-container button.primary:hover {
    background: var(--tracker-accent-hover) !important;
    border-color: var(--tracker-accent-hover) !important;
    color: var(--tracker-accent-text) !important;
}
body .gradio-container button.secondary {
    background: var(--tracker-tab-hover-bg) !important;
    border-color: var(--tracker-border) !important;
    color: var(--tracker-text) !important;
}
body .gradio-container .block,
body .gradio-container .panel,
body .gradio-container .gr-box,
body .gradio-container .form,
body .gradio-container .wrap {
    border-color: var(--tracker-border) !important;
}
"""

def _resolve_asset_path(filename: str) -> Path:
    local_path = Path(__file__).resolve().parent / "assets" / filename
    if local_path.exists():
        return local_path
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            frozen_path = Path(meipass) / "portfolio_management" / "assets" / filename
            if frozen_path.exists():
                return frozen_path
    return local_path


APP_FAVICON_PATH = _resolve_asset_path("Icon_Portfolio_Tracker.png")


def _build_icon_data_uri(icon_path: Path) -> str | None:
    if not icon_path.exists():
        return None
    encoded = base64.b64encode(icon_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


APP_TITLE_ICON_DATA_URI = _build_icon_data_uri(APP_FAVICON_PATH)


def _build_theme(theme_name: str) -> gr.themes.Base:
    _ = theme_name
    # Keep a high-contrast dark palette across both light and dark token sets.
    return gr.themes.Base(
        primary_hue=gr.themes.colors.slate,
        secondary_hue=gr.themes.colors.gray,
        neutral_hue=gr.themes.colors.slate,
    ).set(
        body_background_fill="#0f172a",
        body_background_fill_dark="#0f172a",
        body_text_color="#f8fafc",
        body_text_color_dark="#f8fafc",
        body_text_color_subdued="#cbd5e1",
        body_text_color_subdued_dark="#cbd5e1",
        background_fill_primary="#1e293b",
        background_fill_primary_dark="#1e293b",
        background_fill_secondary="#0f172a",
        background_fill_secondary_dark="#0f172a",
        block_background_fill="#1e293b",
        block_background_fill_dark="#1e293b",
        block_border_color="#475569",
        block_border_color_dark="#475569",
        block_label_background_fill="#334155",
        block_label_background_fill_dark="#334155",
        block_label_text_color="#f8fafc",
        block_label_text_color_dark="#f8fafc",
        block_title_text_color="#f8fafc",
        block_title_text_color_dark="#f8fafc",
        panel_background_fill="#1e293b",
        panel_background_fill_dark="#1e293b",
        panel_border_color="#475569",
        panel_border_color_dark="#475569",
        input_background_fill="#0f172a",
        input_background_fill_dark="#0f172a",
        input_border_color="#475569",
        input_border_color_dark="#475569",
        input_placeholder_color="#94a3b8",
        input_placeholder_color_dark="#94a3b8",
        table_even_background_fill="#1e293b",
        table_even_background_fill_dark="#1e293b",
        table_odd_background_fill="#0f172a",
        table_odd_background_fill_dark="#0f172a",
        table_text_color="#f8fafc",
        table_text_color_dark="#f8fafc",
        table_border_color="#475569",
        table_border_color_dark="#475569",
        checkbox_label_background_fill="#1e293b",
        checkbox_label_background_fill_dark="#1e293b",
        checkbox_label_background_fill_hover="#334155",
        checkbox_label_background_fill_hover_dark="#334155",
        checkbox_label_text_color="#f8fafc",
        checkbox_label_text_color_dark="#f8fafc",
        checkbox_label_text_color_selected="#ffffff",
        checkbox_label_text_color_selected_dark="#ffffff",
        button_secondary_background_fill="#334155",
        button_secondary_background_fill_dark="#334155",
        button_secondary_background_fill_hover="#475569",
        button_secondary_background_fill_hover_dark="#475569",
        button_secondary_text_color="#f8fafc",
        button_secondary_text_color_dark="#f8fafc",
        button_primary_text_color="#ffffff",
        button_primary_text_color_dark="#ffffff",
        border_color_primary="#475569",
        border_color_primary_dark="#475569",
    )


def _mode_changed(
    account_mode: str,
    reporting_currency: str,
    tax_year: str,
    active_only: bool = True,
) -> tuple[object, ...]:
    return (
        *dashboard_scope_changed(account_mode, reporting_currency, active_only=active_only),
        _refresh_tax_report(tax_year, account_mode),
    )


def _accounts_mode_changed(account_mode: str) -> tuple[object, ...]:
    return account_edit_choices_for_mode(account_mode), accounts_for_mode(account_mode)


def _account_broker_dropdowns_changed() -> tuple[object, ...]:
    active_brokers = broker_dropdown_choices()
    all_brokers = broker_dropdown_choices(include_inactive=True)
    return (
        gr.update(
            choices=active_brokers,
            value=active_brokers[0] if active_brokers else None,
        ),
        gr.update(choices=all_brokers),
    )


def build_app() -> gr.Blocks:
    initialize_database()
    settings = load_settings()
    live_accounts = account_choices(account_mode=LIVE_MODE)
    selected_account = live_accounts[0] if live_accounts else default_account_choice()
    selected_portfolio = default_portfolio_choice(selected_account)

    default_theme = settings.theme_name.strip().lower()
    theme_head_script = (
        "<script>(() => {"
        "const key='portfolio_tracker_theme';"
        "const allowed=['base','soft','monochrome','glass','ocean'];"
        f"const fallback='{default_theme}';"
        "const saved=String(localStorage.getItem(key) || fallback).toLowerCase();"
        "const selected=allowed.includes(saved) ? saved : fallback;"
        "const classes=['theme-base','theme-soft','theme-monochrome','theme-glass','theme-ocean'];"
        "document.documentElement.classList.remove(...classes);"
        "document.documentElement.classList.add('theme-' + selected);"
        "localStorage.setItem(key, selected);"
        "})();</script>"
    )

    with gr.Blocks(
        title="Portfolio Tracker",
        theme=_build_theme(settings.theme_name),
        css=APP_THEME_CSS,
        head=theme_head_script,
    ) as app:
        with gr.Row():
            with gr.Column(scale=5):
                if APP_TITLE_ICON_DATA_URI:
                    gr.HTML(
                        (
                            "<div style='display:flex;align-items:center;gap:10px;margin:0 0 8px 0;'>"
                            f"<img src='{APP_TITLE_ICON_DATA_URI}' alt='Portfolio Tracker icon' "
                            "style='width:28px;height:28px;border-radius:6px;' />"
                            "<h1 style='margin:0;'>Portfolio Tracker</h1>"
                            "</div>"
                        )
                    )
                else:
                    gr.Markdown("# Portfolio Tracker")
            with gr.Column(scale=2):
                mode_toggle = gr.Radio(
                    label="Mode",
                    choices=APP_ACCOUNT_MODE_CHOICES,
                    value=LIVE_MODE,
                )
                active_only_checkbox = gr.Checkbox(
                    label="Active portfolios only",
                    value=True,
                )

        # ── Build each tab ────────────────────────────────────────────────
        dashboard = build_dashboard_tab()
        reporting_currency = dashboard["reporting_currency"]
        dashboard_portfolio_filter = dashboard["portfolio_filter"]
        positions_account_filter = dashboard["positions_account_filter"]
        positions_portfolio_filter = dashboard["positions_portfolio_filter"]
        positions_asset_class_filter = dashboard["positions_asset_class_filter"]
        mode_banner_html = dashboard["mode_banner_html"]

        rebalance = build_rebalance_tab(mode_toggle)
        with gr.Tab("Master Data"):
            with gr.Tabs():
                brokers = build_brokers_tab()
                accounts = build_accounts_tab(selected_account, mode_toggle)
                portfolios = build_portfolios_tab(selected_account, mode_toggle, active_only_checkbox)
                build_securities_tab()
        with gr.Tab("Orders and Transactions"):
            with gr.Tabs():
                orders = build_orders_tab(mode_toggle)
                data_entry = build_data_entry_tab(selected_account, selected_portfolio, mode_toggle)
        performance = build_performance_tab(mode_toggle)
        tax = build_tax_tab(mode_toggle)
        build_alerts_tab()
        import_export = build_export_tab(mode_toggle)
        settings_tab = build_settings_tab()

        # Keep the Import / Export paths in sync when they are saved in Settings.
        settings_tab["save_market_data_paths_button"].click(
            fn=lambda prices_path, fx_path: (prices_path.strip(), fx_path.strip()),
            inputs=[
                settings_tab["market_prices_delta_path"],
                settings_tab["fx_rates_delta_path"],
            ],
            outputs=[
                import_export["prices_path"],
                import_export["fx_path"],
            ],
        )

        for broker_button in [
            brokers["save_broker_button"],
            brokers["delete_broker_button"],
            brokers["refresh_brokers_button"],
        ]:
            broker_button.click(
                fn=_account_broker_dropdowns_changed,
                outputs=[
                    accounts["broker_name_input"],
                    accounts["edit_broker_name"],
                ],
            )

        # ── Cross-tab: Dashboard refresh (needs top-level mode_banner_html) ──
        dashboard["refresh_dashboard_button"].click(
            fn=refresh_dashboard,
            inputs=[
                mode_toggle,
                reporting_currency,
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
            ],
            outputs=[
                mode_banner_html,
                dashboard["summary_table"],
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )
        market_data_inputs = [
            dashboard["market_asset_type_filter"],
            dashboard["market_ticker_filter"],
            dashboard["market_start_date"],
            dashboard["market_end_date"],
            dashboard["market_columns_per_row"],
            dashboard["market_tile_height"],
            dashboard["market_volatility_min"],
            dashboard["market_volatility_max"],
            dashboard["market_regression_slope_min"],
            dashboard["market_regression_slope_max"],
            dashboard["market_sharpe_ratio_min"],
            dashboard["market_sharpe_ratio_max"],
            dashboard["market_average_volume_min"],
            dashboard["market_average_volume_max"],
            dashboard["market_price_min"],
            dashboard["market_price_max"],
            dashboard["market_sort_metric"],
            dashboard["market_sort_direction"],
            dashboard["market_ticker_limit"],
        ]
        dashboard["refresh_market_data_button"].click(
            fn=refresh_market_data_tiles,
            inputs=market_data_inputs,
            outputs=[dashboard["market_data_plot"]],
        )
        dashboard["market_asset_type_filter"].change(
            fn=market_data_asset_type_changed,
            inputs=[dashboard["market_asset_type_filter"]],
            outputs=[dashboard["market_ticker_filter"]],
        ).then(
            fn=refresh_market_data_tiles,
            inputs=market_data_inputs,
            outputs=[dashboard["market_data_plot"]],
        )
        for market_data_filter in [
            dashboard["market_ticker_filter"],
            dashboard["market_start_date"],
            dashboard["market_end_date"],
            dashboard["market_columns_per_row"],
            dashboard["market_tile_height"],
            dashboard["market_volatility_min"],
            dashboard["market_volatility_max"],
            dashboard["market_regression_slope_min"],
            dashboard["market_regression_slope_max"],
            dashboard["market_sharpe_ratio_min"],
            dashboard["market_sharpe_ratio_max"],
            dashboard["market_average_volume_min"],
            dashboard["market_average_volume_max"],
            dashboard["market_price_min"],
            dashboard["market_price_max"],
            dashboard["market_sort_metric"],
            dashboard["market_sort_direction"],
            dashboard["market_ticker_limit"],
        ]:
            market_data_filter.change(
                fn=refresh_market_data_tiles,
                inputs=market_data_inputs,
                outputs=[dashboard["market_data_plot"]],
            )

        # ── Cross-tab: Create Account (touches accounts + portfolios + brokers + data_entry) ──
        accounts["create_account_button"].click(
            fn=create_account_callback,
            inputs=[
                accounts["broker_name_input"],
                accounts["account_name_input"],
                accounts["account_currency_code"],
                accounts["new_account_description"],
                accounts["tax_wrapper_type"],
                accounts["is_simulated"],
                mode_toggle,
            ],
            outputs=[
                accounts["account_status"],
                portfolios["portfolio_account_choice"],
                data_entry["account_choice"],
                accounts["edit_account_choice"],
                data_entry["portfolio_choice"],
                brokers["brokers_table"],
                accounts["accounts_table"],
            ],
        )

        # ── Cross-tab: Save Portfolio (touches portfolios + data_entry) ─
        portfolios["create_portfolio_button"].click(
            fn=save_portfolio_callback,
            inputs=[
                portfolios["edit_portfolio_choice"],
                portfolios["portfolio_account_choice"],
                portfolios["new_portfolio_name"],
                portfolios["new_portfolio_description"],
                portfolios["new_portfolio_url"],
                portfolios["new_portfolio_goals"],
                portfolios["new_goal_type"],
                portfolios["new_goal_timeline"],
                portfolios["edit_portfolio_active"],
                mode_toggle,
                portfolios["portfolio_view_filter"],
                active_only_checkbox,
            ],
            outputs=[
                portfolios["portfolio_status"],
                portfolios["portfolio_account_choice"],
                data_entry["account_choice"],
                data_entry["portfolio_choice"],
                portfolios["new_portfolio_name"],
                portfolios["edit_portfolio_choice"],
                portfolios["llm_questions"],
                portfolios["llm_timestamp_label"],
                portfolios["llm_answers"],
                portfolios["portfolio_view_filter"],
                portfolios["portfolios_table"],
                portfolios["portfolio_assets_table"],
            ],
        )

        # ── Cross-tab: Mode toggle (dashboard + performance + tax) ────────
        mode_toggle.change(
            fn=_mode_changed,
            inputs=[mode_toggle, reporting_currency, tax["tax_year"], active_only_checkbox],
            outputs=[
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
                mode_banner_html,
                dashboard["summary_table"],
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
                tax["tax_report"],
            ],
        )
        mode_toggle.change(
            fn=refresh_orders_for_mode,
            inputs=[mode_toggle],
            outputs=[orders["orders_table"]],
        )
        mode_toggle.change(
            fn=refresh_performance_for_mode,
            inputs=[
                mode_toggle,
                performance["benchmark_choice"],
                performance["reporting_currency"],
                performance["risk_free_rate"],
            ],
            outputs=[
                performance["portfolio_filter"],
                performance["start_date"],
                performance["end_date"],
                performance["portfolio_value_plot"],
                performance["performance_plot"],
                performance["drawdown_plot"],
                performance["risk_metrics_table"],
                performance["benchmark_plot"],
                performance["benchmark_metrics_table"],
                performance["correlation_plot"],
                performance["stress_plot"],
                performance["account_facets_plot"],
                performance["category_facets_plot"],
            ],
        )
        mode_toggle.change(
            fn=_rebalance_mode_changed,
            inputs=[mode_toggle],
            outputs=[
                rebalance["rebalance_account"],
                rebalance["rebalance_portfolio"],
                rebalance["saved_target"],
                rebalance["target_allocations_table"],
                rebalance["cash_void_message"],
                rebalance["rebalance_table"],
            ],
        )
        mode_toggle.change(
            fn=_accounts_mode_changed,
            inputs=[mode_toggle],
            outputs=[accounts["edit_account_choice"], accounts["accounts_table"]],
        )
        mode_toggle.change(
            fn=portfolios_mode_changed,
            inputs=[mode_toggle, active_only_checkbox],
            outputs=[
                portfolios["portfolio_account_choice"],
                portfolios["new_portfolio_name"],
                portfolios["edit_portfolio_choice"],
                portfolios["new_portfolio_description"],
                portfolios["new_portfolio_url"],
                portfolios["new_portfolio_goals"],
                portfolios["new_goal_type"],
                portfolios["new_goal_timeline"],
                portfolios["edit_rewritten_goals"],
                portfolios["edit_strategy_recommendation"],
                portfolios["edit_portfolio_active"],
                portfolios["llm_timestamp_label"],
                portfolios["llm_answers"],
                portfolios["llm_questions"],
                portfolios["chat_column"],
                portfolios["ai_chat"],
                portfolios["portfolio_view_filter"],
                portfolios["portfolios_table"],
                portfolios["portfolio_assets_table"],
            ],
        )
        mode_toggle.change(
            fn=data_entry_mode_changed,
            inputs=[mode_toggle],
            outputs=[
                data_entry["txns_table"],
                data_entry["account_choice"],
                data_entry["portfolio_choice"],
                data_entry["transfer_source_account"],
                data_entry["transfer_target_account"],
            ],
        )
        mode_toggle.change(
            fn=_export_scope_changed,
            inputs=[mode_toggle, active_only_checkbox],
            outputs=[import_export["export_portfolio_filter"]],
        )
        reporting_currency.change(
            fn=refresh_dashboard,
            inputs=[
                mode_toggle,
                reporting_currency,
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
            ],
            outputs=[
                mode_banner_html,
                dashboard["summary_table"],
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )
        dashboard_portfolio_filter.change(
            fn=dashboard_portfolio_scope_changed,
            inputs=[mode_toggle, reporting_currency, dashboard_portfolio_filter],
            outputs=[
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
                mode_banner_html,
                dashboard["summary_table"],
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )
        positions_account_filter.change(
            fn=dashboard_position_account_changed,
            inputs=[
                mode_toggle,
                reporting_currency,
                dashboard_portfolio_filter,
                positions_account_filter,
            ],
            outputs=[
                positions_portfolio_filter,
                positions_asset_class_filter,
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )
        positions_portfolio_filter.change(
            fn=dashboard_position_portfolio_changed,
            inputs=[
                mode_toggle,
                reporting_currency,
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
            ],
            outputs=[
                positions_asset_class_filter,
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )
        positions_asset_class_filter.change(
            fn=dashboard_positions_and_charts,
            inputs=[
                mode_toggle,
                reporting_currency,
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
            ],
            outputs=[
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
            ],
        )

        # ── Active-only checkbox: refresh portfolio dropdowns / tables ────
        active_only_checkbox.change(
            fn=_mode_changed,
            inputs=[mode_toggle, reporting_currency, tax["tax_year"], active_only_checkbox],
            outputs=[
                dashboard_portfolio_filter,
                positions_account_filter,
                positions_portfolio_filter,
                positions_asset_class_filter,
                mode_banner_html,
                dashboard["summary_table"],
                dashboard["positions_table"],
                dashboard["asset_allocation_plot"],
                dashboard["currency_allocation_plot"],
                tax["tax_report"],
            ],
        )
        active_only_checkbox.change(
            fn=portfolios_mode_changed,
            inputs=[mode_toggle, active_only_checkbox],
            outputs=[
                portfolios["portfolio_account_choice"],
                portfolios["new_portfolio_name"],
                portfolios["edit_portfolio_choice"],
                portfolios["new_portfolio_description"],
                portfolios["new_portfolio_url"],
                portfolios["new_portfolio_goals"],
                portfolios["new_goal_type"],
                portfolios["new_goal_timeline"],
                portfolios["edit_rewritten_goals"],
                portfolios["edit_strategy_recommendation"],
                portfolios["edit_portfolio_active"],
                portfolios["llm_timestamp_label"],
                portfolios["llm_answers"],
                portfolios["llm_questions"],
                portfolios["chat_column"],
                portfolios["ai_chat"],
                portfolios["portfolio_view_filter"],
                portfolios["portfolios_table"],
                portfolios["portfolio_assets_table"],
            ],
        )
        active_only_checkbox.change(
            fn=_export_scope_changed,
            inputs=[mode_toggle, active_only_checkbox],
            outputs=[import_export["export_portfolio_filter"]],
        )

    return app


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Launch the Portfolio Tracker web UI.")
    parser.add_argument("--host", default=None, help="Server host address to bind.")
    parser.add_argument("--port", type=int, default=None, help="Server TCP port.")
    parser.add_argument(
        "--inbrowser",
        action="store_true",
        help="Open the UI in the default web browser on launch.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Initialize DB, build the Gradio app, and exit without launching.",
    )
    args = parser.parse_args(argv)

    initialize_database()
    app = build_app()
    if args.check:
        print("Portfolio Tracker check passed.")
        return

    launch_kwargs: dict[str, object] = {}
    if APP_FAVICON_PATH.exists():
        launch_kwargs["favicon_path"] = str(APP_FAVICON_PATH)
    if args.host:
        launch_kwargs["server_name"] = args.host
    if args.port is not None:
        launch_kwargs["server_port"] = args.port
    if args.inbrowser:
        launch_kwargs["inbrowser"] = True
    app.launch(**launch_kwargs)



if __name__ == "__main__":
    main()
