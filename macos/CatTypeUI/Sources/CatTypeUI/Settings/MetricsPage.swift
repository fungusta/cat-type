import Charts
import SwiftUI

struct MetricsPage: View {
    @Bindable var model: SettingsModel

    private var chart: MetricsChartData { model.chart }

    var body: some View {
        Form {
            Section {
                HStack(spacing: 12) {
                    StatCard(title: "Today", value: chart.totals.today)
                    StatCard(title: "Last 7 days", value: chart.totals.week)
                    StatCard(title: "All time", value: chart.totals.allTime)
                }
            }
            .listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets())

            Section("Activity") {
                toolbar
                ActivityChart(model: model)
                    .frame(height: 220)
                    .padding(.vertical, 6)
            }
        }
        .formStyle(.grouped)
    }

    private var toolbar: some View {
        HStack(spacing: 12) {
            segmentedControls
            periodControls
        }
    }

    private var segmentedControls: some View {
        HStack(spacing: 12) {
            Picker("Range", selection: Binding(get: { chart.rangeDays }, set: { model.selectRange($0) })) {
                Text("1d").tag(1)
                Text("7d").tag(7)
                Text("30d").tag(30)
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .fixedSize()

            Picker("View", selection: Binding(get: { chart.view }, set: { model.selectMetricsView($0) })) {
                Text("Line").tag("line")
                Text("Columns").tag("columns")
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .fixedSize()
        }
        // A tinted segment draws its label white, unreadable on Butter Sun;
        // untinted segments use the system's raised selected segment.
        .tint(nil)
    }

    private var periodControls: some View {
        HStack(spacing: 12) {
            Spacer(minLength: 8)

            Button { model.previousPeriod() } label: { Image(systemName: "chevron.left") }
                .buttonStyle(.borderless)
                .foregroundStyle(.primary)
                .accessibilityLabel("Previous period")
            Text(chart.shortIntervalLabel)
                .foregroundStyle(.secondary)
                .monospacedDigit()
                .lineLimit(1)
                .help(chart.intervalLabel)
                .accessibilityLabel(chart.intervalLabel)
            Button { model.nextPeriod() } label: { Image(systemName: "chevron.right") }
                .buttonStyle(.borderless)
                .foregroundStyle(chart.canGoNext ? .primary : .tertiary)
                .disabled(!chart.canGoNext)
                .accessibilityLabel("Next period")
        }
    }
}

private struct StatCard: View {
    let title: String
    let value: Int

    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.caption).foregroundStyle(.secondary)
                Text(MetricsChartData.count(value))
                    .font(.title2.weight(.semibold))
                    .monospacedDigit()
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(4)
        }
        .accessibilityElement(children: .combine)
    }
}

private struct ActivityChart: View {
    @Bindable var model: SettingsModel
    @FocusState private var focused: Bool

    private var chart: MetricsChartData { model.chart }

    private var hoverSelection: Binding<Int?> {
        Binding(
            get: { model.chartSelection },
            set: { value in
                guard let value else { model.chartSelection = nil; return }
                model.chartSelection = min(max(0, value), max(0, chart.points.count - 1))
            }
        )
    }

    var body: some View {
        Chart {
            ForEach(chart.points) { point in
                if chart.view == "columns" { column(point) } else { line(point) }
            }
            if let selected = model.chartSelection, chart.points.indices.contains(selected) {
                selection(selected)
            }
        }
        .chartXScale(domain: -0.5...(Double(max(chart.points.count, 1)) - 0.5))
        .chartYScale(domain: 0...chart.yDomainTop)
        .chartXAxis {
            AxisMarks(values: chart.points.filter { $0.label != nil }.map(\.id)) { value in
                AxisGridLine()
                AxisValueLabel(anchor: .top) {
                    if let index = value.as(Int.self), chart.points.indices.contains(index) {
                        Text(chart.points[index].label ?? "")
                    }
                }
            }
        }
        .chartYAxis {
            AxisMarks(position: .leading) { value in
                AxisGridLine()
                AxisValueLabel {
                    if let count = value.as(Int.self) { Text(MetricsChartData.count(count)) }
                }
            }
        }
        .chartXSelection(value: hoverSelection)
        .overlay {
            if chart.isEmpty {
                Text(chart.emptyMessage)
                    .foregroundStyle(.secondary)
                    .padding(8)
                    .background(.background.opacity(0.8), in: RoundedRectangle(cornerRadius: 6))
            }
        }
        .focusable()
        .focused($focused)
        .focusEffectDisabled(false)
        .onKeyPress(.leftArrow) { model.moveSelection(by: -1); return .handled }
        .onKeyPress(.rightArrow) { model.moveSelection(by: 1); return .handled }
        .onKeyPress(.home) { model.selectFirstPoint(); return .handled }
        .onKeyPress(.end) { model.selectLastPoint(); return .handled }
        .accessibilityLabel("Activity chart, \(chart.intervalLabel)")
        .accessibilityValue(model.chartSelection.map { chart.inspectionText(at: $0) } ?? "")
        .animation(.easeOut(duration: 0.2), value: chart)
    }

    private func column(_ point: MetricsChartData.Point) -> some ChartContent {
        let center = Double(point.id)
        let start: Double = center - 0.36
        let end: Double = center + 0.36
        let bottom: Int = 0
        let top: Int = point.value
        let dimmed = model.chartSelection != nil && model.chartSelection != point.id
        // Columns span their own slot on the numeric x scale, from zero up.
        let mark = RectangleMark(
            xStart: PlottableValue.value("Time", start),
            xEnd: PlottableValue.value("Time", end),
            yStart: PlottableValue.value("Keystrokes", bottom),
            yEnd: PlottableValue.value("Keystrokes", top)
        )
        return mark
            .cornerRadius(3)
            .foregroundStyle(Theme.butterStroke.gradient)
            .opacity(dimmed ? 0.55 : 1)
    }

    @ChartContentBuilder
    private func line(_ point: MetricsChartData.Point) -> some ChartContent {
        AreaMark(x: .value("Time", point.id), y: .value("Keystrokes", point.value))
            .foregroundStyle(Theme.butter.opacity(0.22).gradient)
            .interpolationMethod(.monotone)
        LineMark(x: .value("Time", point.id), y: .value("Keystrokes", point.value))
            .foregroundStyle(Theme.butterStroke)
            .lineStyle(StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
            .interpolationMethod(.monotone)
    }

    @ChartContentBuilder
    private func selection(_ index: Int) -> some ChartContent {
        RuleMark(x: .value("Time", index))
            .foregroundStyle(.secondary.opacity(0.5))
            .annotation(
                position: .top, spacing: 4,
                overflowResolution: .init(x: .fit(to: .plot), y: .fit(to: .chart))
            ) {
                Text(chart.inspectionText(at: index))
                    .font(.caption)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 6))
            }
        if chart.view != "columns" {
            PointMark(x: .value("Time", index), y: .value("Keystrokes", chart.points[index].value))
                .foregroundStyle(Theme.butterStroke)
                .symbolSize(60)
        }
    }
}
