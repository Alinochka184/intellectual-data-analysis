(function () {
    "use strict";

    const countFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

    function useModel(props) {
        const api = window.TaipyGui;
        const dispatch = api.useDispatch();
        const context = api.useModule();
        api.useDispatchRequestUpdateOnFirstRender(
            dispatch, props.id, context, props.updateVars, props.updateVarName
        );
        const React = window.TaipyGuiDependencies(props.reactModule);
        const value = api.useDynamicProperty(props.value, props.defaultValue);
        const model = React.useMemo(() => JSON.parse(value), [value]);
        const send = React.useCallback(payload => dispatch(api.createSendActionNameAction(
            props.id, context, { action: props.onAction, ...payload }
        )), [dispatch, context, props.id, props.onAction]);
        return [model, send];
    }

    function Queue(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const h = React.createElement;
        const [model, send] = useModel(props);
        const viewport = React.useRef(null);
        const requested = React.useRef(0);
        React.useEffect(() => {
            requested.current = model.offset;
            if (model.offset === 0 && viewport.current && model.revision !== viewport.current.dataset.revision) {
                viewport.current.scrollTop = 0;
                viewport.current.dataset.revision = model.revision;
            }
        }, [model.offset, model.revision]);
        const rowHeight = 32;
        const columns = [
            ["id", "Номер"], ["kind", "Тип"], ["priority", "Уровень"],
            ["age_days", "Суток"], ["created", "Создан"]
        ];
        function scroll(event) {
            const offset = Math.floor(event.currentTarget.scrollTop / rowHeight / 100) * 100;
            if (offset !== requested.current) {
                requested.current = offset;
                send({ type: "window", offset });
            }
        }
        function open(event, id) {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            send({ type: "incident", incident: id });
        }
        return h("div", { className: "queue-control queue-grid", role: "table", "aria-label": "Очередь инцидентов", "aria-rowcount": model.count + 1 },
            h("div", { className: "queue-head", role: "row" },
                columns.map(([field, label]) => {
                    const selected = model.sort.find(item => item[0] === field);
                    return h("div", { key: field, className: "queue-heading", role: "columnheader" },
                        h("span", null, label),
                        h("span", { className: "sort-arrows" }, [true, false].map(ascending =>
                            h("button", {
                                key: String(ascending), type: "button",
                                className: "sort-arrow" + (selected && selected[1] === ascending ? " active" : ""),
                                "aria-label": label + (ascending ? ": по возрастанию" : ": по убыванию"),
                                "aria-pressed": Boolean(selected && selected[1] === ascending),
                                onClick: () => send({ type: "sort", field, ascending })
                            }, ascending ? "▴" : "▾")
                        ))
                    );
                })
            ),
            h("div", { className: "queue-scroll", ref: viewport, role: "rowgroup", tabIndex: 0, onScroll: scroll },
                model.count === 0 ? h("p", { className: "empty-queue" }, "Нет инцидентов по выбранным фильтрам") :
                h("div", { className: "queue-spacer", style: { height: model.count * rowHeight } },
                    h("div", { className: "queue-window", style: { top: model.offset * rowHeight } },
                        model.rows.map(row => h("div", { className: "queue-row", key: row.id, role: "row" },
                            h("div", { role: "cell" }, h("a", { href: "/?incident=" + row.id, onClick: event => open(event, row.id) }, row.id)),
                            h("div", { role: "cell", className: "queue-kind" }, row.kind),
                            h("div", { role: "cell" }, row.severity),
                            h("div", { role: "cell", className: row.overdue ? "overdue-age" : "" }, row.age),
                            h("div", { role: "cell" }, row.created)
                        ))
                    )
                )
            )
        );
    }

    function IncidentLink(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const [model, send] = useModel(props);
        if (model.id === null) return null;
        return React.createElement("a", {
            className: "detail-card-id", href: "/?incident=" + model.id,
            onClick: event => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                send({ type: "incident", incident: model.id });
            }
        }, "Инцидент № " + model.id);
    }

    function Chart(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const h = React.createElement;
        const [model, send] = useModel(props);
        const root = React.useRef(null);
        const tooltipElement = React.useRef(null);
        const activeTooltip = React.useRef(null);
        const [tooltip, setTooltip] = React.useState(null);
        const [width, setWidth] = React.useState(0);
        function hideTooltip() {
            activeTooltip.current = null;
            setTooltip(null);
        }
        React.useEffect(() => {
            const resize = new ResizeObserver(entries => setWidth(entries[0].contentRect.width));
            resize.observe(root.current);
            return () => resize.disconnect();
        }, []);
        const figure = React.useMemo(() => {
            const result = structuredClone(model);
            if (result.layout.meta && result.layout.meta.field === "days" && width) {
                const axis = result.layout.xaxis;
                const limit = Math.max(1, Math.floor((width - result.layout.margin.l - result.layout.margin.r) / 14.5));
                const step = Math.max(1, Math.ceil(axis.tickvals.length / limit));
                axis.tickvals = axis.tickvals.filter((_, index) => index % step === 0);
                axis.ticktext = axis.ticktext.filter((_, index) => index % step === 0);
                result.layout.meta.values = result.layout.meta.values.filter((_, index) => index % step === 0);
            }
            return result;
        }, [model, width]);
        React.useLayoutEffect(() => {
            if (!tooltip) return;
            const element = tooltipElement.current;
            const rect = element.getBoundingClientRect();
            const left = tooltip.x + 12 + rect.width <= innerWidth - 8
                ? tooltip.x + 12 : tooltip.x - rect.width - 12;
            const top = tooltip.y + 12 + rect.height <= innerHeight - 8
                ? tooltip.y + 12 : tooltip.y - rect.height - 12;
            element.style.left = Math.max(8, Math.min(left, innerWidth - rect.width - 8)) + "px";
            element.style.top = Math.max(8, Math.min(top, innerHeight - rect.height - 8)) + "px";
        }, [tooltip]);
        React.useEffect(() => {
            hideTooltip();
            let graph;
            const click = event => {
                if (event.points.length && event.points[0].customdata) {
                    hideTooltip();
                    send({ type: "toggle", ...event.points[0].customdata });
                }
            };
            const hover = event => {
                if (!event.points.length) return;
                const group = event.points[0].customdata;
                const key = JSON.stringify([group.field, group.value]);
                if (activeTooltip.current && activeTooltip.current.key === key) return;
                const rows = model.data.flatMap(trace => {
                    const index = trace.customdata.findIndex(point => point.field === group.field && point.value === group.value);
                    if (index < 0) return [];
                    const value = trace.orientation === "h" ? trace.x[index] : trace.y[index];
                    return value > 0 ? [{ label: trace.name, value: countFormat.format(value), color: trace.marker.color }] : [];
                });
                if (model.layout.barmode === "stack") rows.reverse();
                let bounds = null;
                let y = event.event.clientY;
                if (model.layout.meta.axis === "y") {
                    const centers = [...root.current.querySelectorAll(".ytick")].map(tick => {
                        const rect = tick.getBoundingClientRect();
                        return rect.top + rect.height / 2;
                    });
                    const index = model.layout.meta.values.indexOf(group.value);
                    const rect = root.current.getBoundingClientRect();
                    bounds = {
                        top: index === 0 ? rect.top : (centers[index - 1] + centers[index]) / 2,
                        bottom: index === centers.length - 1 ? rect.bottom : (centers[index] + centers[index + 1]) / 2
                    };
                    y = centers[index];
                }
                activeTooltip.current = { key, bounds };
                setTooltip({
                    rows, x: event.event.clientX, y,
                    title: group.field === "days" ? group.value.split("-").reverse().join(".") : null
                });
            };
            const attach = () => {
                const candidate = root.current.querySelector(".js-plotly-plot");
                if (candidate && typeof candidate.on === "function") {
                    graph = candidate;
                    graph.on("plotly_click", click);
                    graph.on("plotly_hover", hover);
                    observer.disconnect();
                }
            };
            const observer = new MutationObserver(attach);
            observer.observe(root.current, { childList: true, subtree: true });
            attach();
            return () => {
                observer.disconnect();
                if (graph) {
                    graph.removeListener("plotly_click", click);
                    graph.removeListener("plotly_hover", hover);
                }
            };
        }, [send, model, width]);
        function pointerMove(event) {
            const active = activeTooltip.current;
            if (active && active.bounds && (event.clientY < active.bounds.top || event.clientY > active.bounds.bottom)) {
                hideTooltip();
            }
        }
        function tickClick(event) {
            const meta = figure.layout.meta;
            if (!meta) return;
            const tick = event.target.closest("." + meta.axis + "tick");
            if (!tick) return;
            const index = [...root.current.querySelectorAll("." + meta.axis + "tick")].indexOf(tick);
            send({ type: "toggle", field: meta.field, value: meta.values[index] });
        }
        const chart = React.useMemo(() =>
            h(window.TaipyGui.Chart, {
                figure: [figure], height: "100%", width: "100%",
                plotConfig: JSON.stringify({ displayModeBar: false, responsive: true, scrollZoom: false, displaylogo: false }),
                className: "chart-surface"
            }), [figure]
        );
        return h("div", {
            className: "panel-chart", ref: root, onClickCapture: tickClick,
            onPointerMove: pointerMove, onPointerLeave: hideTooltip
        }, chart,
            tooltip ? h("div", {
                className: "chart-tooltip", role: "tooltip", ref: tooltipElement,
                style: { left: tooltip.x, top: tooltip.y }
            },
                tooltip.title ? h("div", { className: "chart-tooltip-title" }, tooltip.title) : null,
                tooltip.rows.map(row => h("div", { className: "chart-tooltip-row", key: row.label },
                    h("span", { className: "chart-tooltip-swatch", style: { background: row.color } }),
                    h("span", null, row.label), h("span", { className: "chart-tooltip-value" }, row.value)
                ))
            ) : null
        );
    }

    function Selections(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const h = React.createElement;
        const [model, send] = useModel(props);
        const [open, setOpen] = React.useState(null);
        const [query, setQuery] = React.useState("");
        const [anchor, setAnchor] = React.useState({ left: 0, top: 0 });
        const root = React.useRef(null);
        React.useEffect(() => {
            const outside = event => { if (!root.current.contains(event.target)) setOpen(null); };
            const escape = event => { if (event.key === "Escape") setOpen(null); };
            document.addEventListener("pointerdown", outside);
            document.addEventListener("keydown", escape);
            return () => {
                document.removeEventListener("pointerdown", outside);
                document.removeEventListener("keydown", escape);
            };
        }, []);
        const visible = model.groups.filter(group => group.values.length);
        const group = model.groups.find(item => item.field === open);
        function expand(event, field) {
            const rect = event.currentTarget.getBoundingClientRect();
            setAnchor({ left: Math.min(rect.left, innerWidth - 360), top: rect.bottom + 4 });
            setQuery("");
            setOpen(open === field ? null : field);
        }
        return h("div", { className: "selection-strip", ref: root },
            h("span", { className: "selection-caption" }, "Выбрано:"),
            visible.length === 0 ? h("span", null, "Все инциденты") :
                visible.map(item => {
                    const labels = item.options.filter(option => item.values.includes(option.value)).map(option => option.label);
                    return h("div", { key: item.field, className: "selection-chip" },
                        h("button", { type: "button", "aria-expanded": open === item.field,
                            onClick: event => expand(event, item.field) }, item.label + ": " + labels.join(", "), " ▾"),
                        h("button", { type: "button", className: "clear-selection", "aria-label": "Убрать выбор: " + item.label,
                            onClick: () => { setOpen(null); send({ type: "clear", field: item.field }); } }, "×")
                    );
                }),
            group ? h("div", { className: "selection-popup", style: anchor },
                h("input", { value: query, placeholder: "Найти", "aria-label": "Найти значение", onChange: event => setQuery(event.target.value) }),
                h("div", { role: "listbox", "aria-label": group.label, "aria-multiselectable": true },
                    group.options.filter(option => option.label.toLocaleLowerCase("ru").includes(query.toLocaleLowerCase("ru"))).map(option =>
                        h("button", { key: option.value, type: "button", role: "option", "aria-selected": group.values.includes(option.value),
                            onClick: () => send({ type: "toggle", field: group.field, value: option.value }) },
                            h("span", { className: "selection-check", "aria-hidden": true }, group.values.includes(option.value) ? "✓" : ""), option.label)
                    )
                )
            ) : null
        );
    }

    function Legend(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const h = React.createElement;
        const [model, send] = useModel(props);
        return h("div", { className: "severity-key" }, model.items.map(item =>
            h("button", { key: item.value, type: "button", className: model.selected.includes(item.value) ? "selected-severity" : "",
                "aria-pressed": model.selected.includes(item.value), onClick: () => send({ type: "toggle", field: "severities", value: item.value }) },
                h("span", { className: "severity-swatch", style: { background: item.color } }), item.label)
        ));
    }

    window.SocWidgets = { Queue, IncidentLink, Chart, Selections, Legend };
}());
