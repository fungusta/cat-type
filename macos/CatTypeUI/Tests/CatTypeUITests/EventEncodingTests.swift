import XCTest
@testable import CatTypeUI

final class EventEncodingTests: XCTestCase {
    func testClosedEncodes() {
        XCTAssertEqual(UIEvent.closed.json(), #"{"event":"closed"}"#)
    }

    func testFieldsEncodeWithSortedKeys() {
        let event = UIEvent("try-on", ["slot": .string("hat"), "item": .string("crown")])
        XCTAssertEqual(event.json(), #"{"event":"try-on","item":"crown","slot":"hat"}"#)
    }

    func testJSONValueRoundTrips() throws {
        let data = Data(#"{"a":[1,2.5,true,null,"x"],"b":{"c":"d"}}"#.utf8)
        let value = try JSONDecoder().decode(JSONValue.self, from: data)
        XCTAssertEqual(value["a"]?[0]?.intValue, 1)
        XCTAssertEqual(value["a"]?[1]?.doubleValue, 2.5)
        XCTAssertEqual(value["a"]?[2]?.boolValue, true)
        XCTAssertEqual(value["a"]?[3], .null)
        XCTAssertEqual(value["b"]?["c"]?.stringValue, "d")
    }

    func testIntValueOfAnOutOfRangeNumberIsNilNotACrash() {
        // A corrupt usage file can hold any count; Int(Double) would trap.
        XCTAssertNil(JSONValue.number(1e300).intValue)
        XCTAssertNil(JSONValue.number(.infinity).intValue)
        XCTAssertNil(JSONValue.number(.nan).intValue)
        XCTAssertEqual(JSONValue.number(42).intValue, 42)
    }
}
