# sankey utils
import pandas as pd
import plotly.graph_objects as go
import matplotlib.colors as mcolors
import random
import numpy as np
import re

def create_sankey_figure(df_main, df_citations, title="STATE RESPONSES"):
    df_long = prepare_merged_dataframe(df_main, df_citations)
    sankey_traces, target_columns = create_sankey_data(df_long)

    fig = go.Figure(data=sankey_traces)
    fig.update_layout(
        hoverlabel=dict(
            bgcolor="white",
            font_size=13,
            font_family="Arial",
            font_color="black",
            bordercolor="#333333"
        ),
        title={
            'text': title,
            'y': 0.95,
            'x': 0.5,
            'xanchor': 'center',
            'yanchor': 'top',
            'font': {'size': 18}
        },
        font={'size': 12},
        height=700,
        width=1200,
        margin={'l': 50, 'r': 50, 'b': 100, 't': 100, 'pad': 10},
        plot_bgcolor='white',
        updatemenus=[create_sankey_dropdown_menu(target_columns)],
    )
    return fig

def create_sankey_data(df_long):
    """Prepara datos para el Sankey con citas integradas"""

    origin_state = 'iso'
    target_columns = df_long['Question_clean'].unique()

    sankey_traces = []

    for i, target in enumerate(target_columns):

        df_filtered = df_long[df_long['Question_clean'] == target]


        # Excluir filas sin respuesta (NaN real o texto tipo "nan", "<nan>", "<NA>", "None", vacío).
        # Solo afecta a esta pregunta: el país sigue apareciendo en las demás.
        valores_nulos = {'nan', '<nan>', '<na>', 'none', 'null', ''}
        df_filtered = df_filtered[
            df_filtered['Answer'].notna()
            & ~df_filtered['Answer'].astype(str).str.strip().str.lower().isin(valores_nulos)
        ]

        df_grouped = (
            df_filtered
            .groupby([origin_state, 'Answer'])
            .agg(
                value=('iso', 'size'),
                citation=('Citation', lambda x: wrap_text('; '.join(x.unique()), 60)),
                pincite=('Pincite_Text', lambda x: wrap_text('; '.join(x.unique()), 60)),
                url=('Source_URL', lambda x: next((u for u in x if u), ""))
            )
            .reset_index()
        )

        df_grouped.columns = ['source', 'target', 'value', 'citation', 'pincite', 'url']

        # Only show each label when there's real content -- keeps the
        # tooltip clean instead of showing empty/placeholder labels.
        def format_citation(c):
            if c and c != 'No citation available':
                return f"<br><br><b>Citation:</b><br>{c}"
            return ""

        def format_pincite(p):
            if p and p != 'No source available':
                return f"<br><br><b>Source:</b><br>{p}"
            return ""

        df_grouped['citation_display'] = df_grouped['citation'].apply(format_citation)
        df_grouped['pincite_display'] = df_grouped['pincite'].apply(format_pincite)

        # Fixed node order: answers in ANSWER_ORDER on the right, and states
        # on the left grouped by their answer (A-Z inside each group), so
        # streams never cross. If a state has more than one answer for the
        # same question, it is grouped under the first one in ANSWER_ORDER.
        answers = sorted(df_grouped['target'].unique(), key=answer_rank)
        state_group = (
            df_grouped
            .assign(_rank=df_grouped['target'].map(answer_rank))
            .groupby('source')['_rank']
            .min()
        )
        states = sorted(state_group.index, key=lambda s: (state_group[s], s))

        unique_labels = states + answers

        mapping_dict = {k: v for v, k in enumerate(unique_labels)}

        # Labels shown on the chart: answers carry the number of states that
        # gave them, e.g. "Yes (25)". mapping_dict keeps using the raw names.
        states_per_answer = df_grouped.groupby('target')['source'].nunique()
        display_labels = states + [
            answer_label(a, states_per_answer[a]) for a in answers
        ]

        # Plotly stacks the streams entering/leaving a node in the order the
        # links are listed, so the links must follow the node order too.
        df_grouped = (
            df_grouped
            .assign(_s=df_grouped['source'].map(mapping_dict),
                    _t=df_grouped['target'].map(mapping_dict))
            .sort_values(['_s', '_t'])
            .drop(columns=['_s', '_t'])
            .reset_index(drop=True)
        )

        state_sizes = df_grouped.groupby('source')['value'].sum()
        answer_sizes = df_grouped.groupby('target')['value'].sum()
        x_left, x_right = column_x_positions(2)

        node_config = {
            # 500 px = figure height (700) minus top/bottom margins.
            'pad': node_pad(max(len(states), len(answers)), 500),
            'thickness': 15,
            'line': {'color': 'black', 'width': 0.5},
            'label': display_labels,
            'color': '#1f77b4',
            'x': [x_left] * len(states) + [x_right] * len(answers),
            'y': (column_y_positions([state_sizes[s] for s in states])
                  + column_y_positions([answer_sizes[a] for a in answers])),
        }

        link_config = {
            'source': df_grouped['source'].map(mapping_dict),
            'target': df_grouped['target'].map(mapping_dict),
            'value': df_grouped['value'],
            'color': 'rgba(150,150,150,0.3)',
            'customdata': df_grouped[['citation_display', 'pincite_display', 'url']].values,
            'hovertemplate': (
                '<b>%{source.label} → %{target.label}</b>'
                '%{customdata[0]}'
                '%{customdata[1]}'
                '<extra></extra>'
            )
        }

        sankey_traces.append(
            go.Sankey(
                # "snap" keeps the order given by node x/y and only nudges
                # nodes apart if they would overlap.
                arrangement="snap",
                node=node_config,
                link=link_config,
                visible=(i == 0)
            )
        )

    return sankey_traces, target_columns

# ---------------------------------------------------------------------------
# Node ordering
# answer_rank, column_y_positions, node_pad, column_x_positions added to avoid
# crossing of streams for responses, addressing team's request to have <yes>,
# <no>, ...etc grouped together for plots.
# ---------------------------------------------------------------------------

# Top-to-bottom order of answers (lowercase, as normalized in the data).
# Answers not listed here go after these, alphabetically.
ANSWER_ORDER = ["yes", "no", "ambiguous", "silent"]

def answer_rank(answer):
    """Sort key that puts answers in ANSWER_ORDER, then the rest A-Z."""
    a = str(answer).strip().lower()
    if a in ANSWER_ORDER:
        return (ANSWER_ORDER.index(a), a)
    return (len(ANSWER_ORDER), a)


def column_y_positions(sizes, gap_share=0.15):
    """Vertical centers (0-1) for the nodes of one column, stacked top to
    bottom in the given order, each one as tall as its share of the flow.

    Plotly reads node.y as the node's center and rejects exactly 0 or 1,
    so values are kept inside (0.001, 0.999)."""
    n = len(sizes)
    if n == 0:
        return []
    if n == 1:
        return [0.5]
    total = float(sum(sizes)) or 1.0
    usable = 0.98 - gap_share
    gap = gap_share / (n - 1)
    y = 0.01
    centers = []
    for s in sizes:
        h = usable * s / total
        centers.append(min(max(y + h / 2, 0.001), 0.999))
        y += h + gap
    return centers


def node_pad(max_nodes_in_column, plot_height_px, max_pad=30):
    """Gap in pixels between nodes. With fixed positions Plotly enforces the
    full pad, so a long column (one node per state) would overflow the chart;
    shrink the pad so the tallest column always fits."""
    fit = int(plot_height_px * 0.6 / max(max_nodes_in_column, 1))
    return max(1, min(max_pad, fit))


def column_x_positions(n_columns):
    """Horizontal position (0-1) of each column, evenly spaced."""
    if n_columns == 1:
        return [0.5]
    return [0.001 + i * (0.998 / (n_columns - 1)) for i in range(n_columns)]

def answer_label(answer, n_states):
    """Answer node label with its state count, e.g. "Yes (25)"."""
    return f"{str(answer).capitalize()} ({n_states})"

def prepare_merged_dataframe(df_main, df_citations):

    # Asegurar que no haya columnas duplicadas
    df_main = df_main.loc[:, ~df_main.columns.duplicated()]

    # Columnas de preguntas (todo excepto State e ISO)
    question_columns = [
        col for col in df_main.columns
        if col not in ['State', 'iso']
    ]

    # Pasar main a formato largo
    df_long = df_main.melt(
        id_vars=['State', 'iso'],
        value_vars=question_columns,
        var_name='Question',
        value_name='Answer'
    )

    # Limpiar preguntas en ambas hojas
    df_long['Question_clean'] = df_long['Question'].apply(clean_question)
    df_citations['Question_clean'] = df_citations['Question'].apply(clean_question)

    # Normalize answer text -- strip trailing punctuation too, since some
    # citation rows have "Yes." (with period) while the main CSV has "Yes"
    # (without), which would otherwise break the merge for that row.
    df_long['Answer'] = df_long['Answer'].astype(str).str.strip().str.lower().str.rstrip('.')
    df_citations['Answer'] = df_citations['Answer'].astype(str).str.strip().str.lower().str.rstrip('.')

    # Force 'iso' to string type on both sides -- avoids a dtype mismatch
    # (object vs float64) when df_citations['iso'] has empty/NaN cells,
    # e.g. while it's still being filled in manually.
    df_long['iso'] = df_long['iso'].astype(str)
    df_citations['iso'] = df_citations['iso'].astype(str)

    # Merge por ISO + Question + Answer
    df_long = df_long.merge(
        df_citations[['iso', 'Question_clean', 'Answer', 'Citation', 'Pincite_Text', 'Source_URL']],
        on=['iso', 'Question_clean', 'Answer'],
        how='left'
    )

    df_long['Citation'] = df_long['Citation'].fillna("No citation available")
    df_long['Pincite_Text'] = df_long['Pincite_Text'].fillna("No source available")
    df_long['Source_URL'] = df_long['Source_URL'].fillna("")

    return df_long


def create_issue_demscore_sankey_figure(df_issue, df_dem, df_citations):
    """Crea la figura completa del Sankey de Use of Force vs Democracy Score"""
    num_col = len(df_issue.columns)
    final_index = num_col + 1
    target_columns = list(df_issue.columns[2:final_index])

    sankey_figs = create_issue_demscore_sankey_data(
        df_issue,
        df_dem,
        df_citations,
        target_columns
    )
    buttons = create_demscore_sankey_buttons(target_columns)
    fig = go.Figure(data=sankey_figs)

    fig.update_layout(
        font_size=12,
        height=800,
        width=1200,
        margin=dict(l=50, r=50, b=100, t=100, pad=20),
        plot_bgcolor='white',
        updatemenus=[{
            'buttons': buttons,
            'direction': 'down',
            'showactive': True,
            'x': 0.5,
            'xanchor': 'center',
            'y': 1.15,
            'yanchor': 'top',
            'bgcolor': 'white',
            'bordercolor': '#cccccc',
            'borderwidth': 1
        }]
    )

    return fig


def create_issue_demscore_sankey_data(df_issue, df_dem, df_citations, target_columns):
    """Prepara datos para el Sankey de Use of Force vs Democracy Score
       con citas en country → score_range."""

    sankey_figs = []

    # ==============================
    # 🔹 Merge base UNA sola vez
    # ==============================
    base_df = pd.merge(
        df_issue,
        df_dem[['iso', 'dem_score']],
        on='iso',
        how='inner'
    )

    # ==============================
    # 🔹 Limpieza global de citas
    # ==============================
    df_citations = df_citations.copy()
    df_citations['Answer'] = df_citations['Answer'].astype(str).str.strip().str.lower().str.rstrip('.')
    df_citations['Question_clean'] = df_citations['Question'].apply(clean_question)

    # Force 'iso' to string on both sides -- avoids the same object/float64
    # dtype mismatch we hit on the regular Sankey, in case citations 'iso'
    # still has empty cells.
    df_citations['iso'] = df_citations['iso'].astype(str)

    df_citations = (
        df_citations
        .groupby(['iso', 'Question_clean', 'Answer'], as_index=False)
        .agg({
            'Citation': lambda x: '; '.join(
                sorted(set(str(i) for i in x if pd.notna(i)))
            ),
            'Pincite_Text': lambda x: '; '.join(
                sorted(set(str(i) for i in x if pd.notna(i)))
            ),
            'Source_URL': lambda x: next((u for u in x if pd.notna(u) and u), "")
        })
    )

    # ==============================
    # 🔹 Loop por pregunta
    # ==============================
    for question in target_columns:

        merged_df = base_df[['iso', 'dem_score', question]].dropna().copy()
        if merged_df.empty:
            continue

        # Normalizar respuestas
        merged_df[question] = merged_df[question].astype(str).str.strip().str.lower().str.rstrip('.')

        # 🔹 Una fila por país
        merged_df = merged_df.drop_duplicates(subset=['iso'])

        # 🔹 Merge con citas
        question_clean = clean_question(question)
        citations_filtered = df_citations[df_citations['Question_clean'] == question_clean][
            ['iso', 'Answer', 'Citation', 'Pincite_Text', 'Source_URL']]

        merged_df = merged_df.merge(
            citations_filtered,
            left_on=['iso', question],
            right_on=['iso', 'Answer'],
            how='left'
        )

        merged_df['Citation'] = merged_df['Citation'].fillna("No citation available")
        merged_df['Pincite_Text'] = merged_df['Pincite_Text'].fillna("No source available")
        merged_df['Source_URL'] = merged_df['Source_URL'].fillna("")
        merged_df['iso'] = merged_df['iso'].astype(str)

        # ==============================
        # 🔹 Crear bins democracia
        # ==============================
        bins = [0, 2, 4, 5, 6, 7, 8, 9, 10]
        labels = ['[0-2)', '[2-4)', '[4-5)', '[5-6)', '[6-7)', '[7-8)', '[8-9)', '[9-10]']

        merged_df['score_range'] = pd.cut(
            merged_df['dem_score'],
            bins=bins,
            right=False,
            labels=labels
        )
        merged_df.loc[merged_df['dem_score'] == 10, 'score_range'] = '[9-10]'

        # ==============================
        # 🔹 Construcción de nodos
        # ==============================
        # ranges -> lowest to highest schore (bin order above)
        # responses -> ANSWER_ORDER
        # countries -> grouped by range, then by response, then a-z
        # Country -> range streams never cross; range -> response stream
        # only cross where states in a range actually answered differently

        present_ranges = set(merged_df['score_range'].dropna().astype(str))
        ranges = [l for l in labels if l in present_ranges]
        responses = sorted(merged_df[question].unique().tolist(), key=answer_rank)

        country_key = (
            merged_df
            .dropna(subset=['score_range'])
            .assign(
                _range=lambda d: d['score_range'].astype(str).map(ranges.index),
                _resp=lambda d: d[question].map(answer_rank),
            )
            .groupby('iso')[['_range', '_resp']]
            .min()
        )
        countries = sorted(
            country_key.index,
            key=lambda c: (country_key.at[c, '_range'], country_key.at[c, '_resp'], c)
        )

        nodes = countries + ranges + responses
        node_indices = {node: idx for idx, node in enumerate(nodes)}

        country_sizes = merged_df.groupby('iso').size()
        range_sizes = merged_df.groupby(merged_df['score_range'].astype(str)).size()
        response_sizes = merged_df.groupby(question).size()
        x_countries, x_ranges, x_responses = column_x_positions(3)
        node_x = ([x_countries] * len(countries)
                  + [x_ranges] * len(ranges)
                  + [x_responses] * len(responses))
        node_y = (column_y_positions([country_sizes[c] for c in countries])
                  + column_y_positions([range_sizes[r] for r in ranges])
                  + column_y_positions([response_sizes[r] for r in responses]))

        links = []
        customdata = []

        # ==============================
        # 🔹 Stage 1: country → score_range (con citas)
        # ==============================
        stage1_counts = (
            merged_df
            .groupby(['iso', 'score_range'], observed=True)
            .agg(
                count=('iso', 'size'),
                citation=('Citation', lambda x: wrap_text(
                    '; '.join(sorted(set(str(i) for i in x if pd.notna(i)))), 60
                )),
                pincite=('Pincite_Text', lambda x: wrap_text(
                    '; '.join(sorted(set(str(i) for i in x if pd.notna(i)))), 60
                )),
                url=('Source_URL', lambda x: next((u for u in x if u), ""))
            )
            .reset_index()
        )
        # Links must follow the node order (see create_sankey_data).
        stage1_counts['score_range'] = stage1_counts['score_range'].astype(str)
        stage1_counts = stage1_counts.sort_values(
            by=['iso', 'score_range'],
            key=lambda col: col.map(node_indices)
        )

        for _, row in stage1_counts.iterrows():
            links.append({
                'source': node_indices[row['iso']],
                'target': node_indices[row['score_range']],
                'value': row['count']
            })
            # Only show each label when there's real content.
            if row['citation'] and row['citation'] != 'No citation available':
                citation_display = f"<br><br><b>Citation:</b><br>{row['citation']}"
            else:
                citation_display = ""
            if row['pincite'] and row['pincite'] != 'No source available':
                pincite_display = f"<br><br><b>Source:</b><br>{row['pincite']}"
            else:
                pincite_display = ""
            customdata.append([citation_display, pincite_display, row['url']])

        # ==============================
        # 🔹 Stage 2: score_range → response (solo valores)
        # ==============================
        stage2_counts = (
            merged_df
            .groupby(['score_range', question], observed=True)
            .agg(count=('iso', 'size'))
            .reset_index()
        )
        stage2_counts['score_range'] = stage2_counts['score_range'].astype(str)
        stage2_counts = stage2_counts.sort_values(
            by=['score_range', question],
            key=lambda col: col.map(node_indices)
        )

        for _, row in stage2_counts.iterrows():
            links.append({
                'source': node_indices[row['score_range']],
                'target': node_indices[row[question]],
                'value': row['count']
            })
            customdata.append(["", "", ""])  # no citation for this stage

        # ==============================
        # 🔹 Crear la figura Sankey
        # ==============================
        fig = go.Sankey(
            arrangement="snap",
            node=dict(
                # 600 px = figure height (800) minus top/bottom margins.
                pad=node_pad(len(countries), 600, max_pad=25),
                thickness=20,
                line=dict(color='black', width=0.5),
                # Responses show their country count, e.g. "Yes (25)".
                label=(countries + ranges + [
                    answer_label(r, merged_df.loc[merged_df[question] == r, 'iso'].nunique())
                    for r in responses
                ]),
                x=node_x,
                y=node_y,
                color=['#1f77b4'] * len(countries) +
                      ['#ff7f0e'] * len(ranges) +
                      ['#2ca02c'] * len(responses)
            ),
            link=dict(
                source=[link['source'] for link in links],
                target=[link['target'] for link in links],
                value=[link['value'] for link in links],
                color='rgba(150,150,150,0.3)',
                customdata=customdata,
                hovertemplate=(
                    '<b>%{source.label} → %{target.label}</b>'
                    '%{customdata[0]}'
                    '%{customdata[1]}'
                    '<extra></extra>'
                )
            ),
            visible=(question == target_columns[0]),
            hoverlabel=dict(
                bgcolor='rgba(255,255,255,0.9)',
                font_size=12,
                font_color='black',
                bordercolor='black'
            )
        )

        sankey_figs.append(fig)

    return sankey_figs


def truncate_label(text, max_length=100):
    """Shortens a question for display in the dropdown button, so very
    long questions (e.g. Self Defense) don't force the dropdown box wider
    than the chart area and get visually clipped."""
    if len(text) <= max_length:
        return text
    return text[:max_length].rstrip() + "..."


def create_sankey_dropdown_menu(target_columns):
    """Crea el menú desplegable para los Sankeys"""
    return {
        'buttons': [
            {
                'args': [{'visible': [j == i for j in range(len(target_columns))]}],
                'label': truncate_label(target),
                'method': 'update'
            } for i, target in enumerate(target_columns)
        ],
        'direction': 'down',
        'showactive': True,
        'x': 0.5,
        'xanchor': 'center',
        'y': 1.25,
        'yanchor': 'top',
        'bgcolor': 'white',
        'bordercolor': '#cccccc',
        'borderwidth': 1
    }


def create_demscore_sankey_buttons(target_columns):
    """Crea los botones para el Sankey de Democracy Score"""
    buttons = []
    for i, question in enumerate(target_columns):
        visibility = [False] * len(target_columns)
        visibility[i] = True
        buttons.append(dict(
            args=[{'visible': visibility}],
            label=truncate_label(question),
            method="update"
        ))
    return buttons


def create_uof_art51_nato_sankey(df_force, df_nato):
    ## generates the colors randomly for each Iso
    def rgba_str(color, alpha=0.5):
        r, g, b = mcolors.to_rgb(color)
        r, g, b = int(r * 255), int(g * 255), int(b * 255)
        return f'rgba({r},{g},{b},{alpha})'

    ## clean spaces and capitalization
    df_nato.columns = df_nato.columns.str.strip().str.capitalize()
    df_force.columns = df_force.columns.str.strip().str.capitalize()

    ## map y and n from Nato (y/n) column
    df_nato["Nato (y/n)"] = df_nato["Nato (y/n)"].map({"Y": "NATO", "N": "Non-NATO"})

    ## merge the datasets
    merged_df = pd.merge(df_force, df_nato, on='Iso', how='inner')

    ## define responses hard coded column to look at
    valid_answers = ['Yes', 'No', 'Silent', 'Ambiguous']
    key_question = df_force.columns[15]

    ## nodes for each step
    countries = merged_df['Iso'].unique().tolist()
    nato_status = sorted(merged_df['Nato (y/n)'].unique().tolist())
    responses = valid_answers
    nodes = countries + nato_status + responses
    node_indices = {node: idx for idx, node in enumerate(nodes)}

    ## this brings in the color def assign a unique color to each country
    color_palette = list(mcolors.TABLEAU_COLORS.values())
    random.shuffle(color_palette)
    country_colors = {
        country: color_palette[i % len(color_palette)]
        for i, country in enumerate(countries)
    }

    ## group stages instead stage 1 and stage 2 data
    stage1 = merged_df.groupby(['Iso', 'Nato (y/n)']).size().reset_index(name='count')
    stage2 = merged_df.groupby(['Iso', 'Nato (y/n)', key_question]).size().reset_index(name='count')

    ## build links using merged columns and color def
    def build_links(highlight_country):
        links = []
        for _, row in stage1.iterrows():
            alpha = 1.0 if row['Iso'] == highlight_country else 0.15
            links.append(dict(
                source=node_indices[row['Iso']],
                target=node_indices[row['Nato (y/n)']],
                value=row['count'],
                color=rgba_str(country_colors[row['Iso']], alpha)
            ))
        for _, row in stage2.iterrows():
            if row[key_question] in valid_answers:
                alpha = 1.0 if row['Iso'] == highlight_country else 0.15
                links.append(dict(
                    source=node_indices[row['Nato (y/n)']],
                    target=node_indices[row[key_question]],
                    value=row['count'],
                    color=rgba_str(country_colors[row['Iso']], alpha)
                ))
        return links

    ## defaults to first country should be interactive
    default_country = countries[0]
    links = build_links(default_country)

    sankey_links = dict(
        source=[l['source'] for l in links],
        target=[l['target'] for l in links],
        value=[l['value'] for l in links],
        color=[l['color'] for l in links]
    )

    fig = go.Figure(data=[go.Sankey(
        # arrangement="snap",
        node=dict(
            pad=20,
            thickness=20,
            line=dict(color="blue", width=0.5),
            label=nodes,
            color="gold"
        ),
        link=sankey_links
    )])

    ## creates the dropdown menu will substitute name of country into title based on chosen selection
    buttons = []
    for country in countries:
        new_links = build_links(country)
        buttons.append(dict(
            label=country,
            method="update",
            args=[{"link": dict(
                source=[l['source'] for l in new_links],
                target=[l['target'] for l in new_links],
                value=[l['value'] for l in new_links],
                color=[l['color'] for l in new_links]
            )},
                {"title": f"Statement on Article 51 by {country}"}]
        ))
    fig.update_layout(
        title=f"Statement on Article 51 by {default_country}",
        font_size=12,
        updatemenus=[dict(
            active=0,
            buttons=buttons,
            direction="down",
            showactive=True,
            x=1.05,
            xanchor="left",
            y=1,
            yanchor="top"
        )]
    )
    return fig


QUESTION_PREFIX_PATTERN = re.compile(
    r'^\s*(?:'
    r'\(\d+(?:\.\d+)*\)'
    r'|\d+[a-zA-Z]\)'
    r'|\d+[a-zA-Z]\.'
    r'|\d+(?:\.\d+)*\.'
    r'|\d+(?:\.\d+)*\)'
    r'|\d+(?:\.\d+)*(?=\()'
    r'|\([a-zA-Z]\)'
    r'|[a-zA-Z]\)'
    r'|[a-zA-Z]\.(?=\s|$)'
    r'|\([ivxlcdmIVXLCDM]+\))'
    r'\s*'
)


def clean_question(text):
    if pd.isna(text):
        return text
    text = text.strip()
    text = re.sub(r'\s+', ' ', text)
    prev = None
    while prev != text:
        prev = text
        text = QUESTION_PREFIX_PATTERN.sub('', text, count=1)
    text = re.sub(r'^\s*[\.\:\-\–]+\s*', '', text)
    text = text.rstrip('?. ')
    text = text.strip().lower()
    if text:
        text = text[0].upper() + text[1:]
    return text

import textwrap

def wrap_text(text, width=60):
    if pd.isna(text):
        return text
    return "<br>".join(textwrap.wrap(text, width=width))
