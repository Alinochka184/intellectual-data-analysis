(function () {
    "use strict";

    function useModel(props) {
        const api = window.TaipyGui;
        const dispatch = api.useDispatch();
        const context = api.useModule();
        api.useDispatchRequestUpdateOnFirstRender(
            dispatch, props.id, context, props.updateVars, props.updateVarName
        );
        const model = JSON.parse(api.useDynamicProperty(props.value, props.defaultValue));
        const send = payload => dispatch(api.createSendActionNameAction(
            props.id, context, { action: props.onAction, ...payload }
        ));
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
            ["age_days", "Суток"], ["sla_minutes", "Лимит SLA"]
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
                            h("div", { role: "cell" }, row.sla)
                        ))
                    )
                )
            )
        );
    }

    function IncidentLink(props) {
        const React = window.TaipyGuiDependencies(props.reactModule);
        const [model, send] = useModel(props);
        return React.createElement("a", {
            className: "detail-card-id", href: "/?incident=" + model.id,
            onClick: event => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                send({ type: "incident", incident: model.id });
            }
        }, "Инцидент № " + model.id);
    }

    window.SocWidgets = { Queue, IncidentLink };
}());
