package example.workshop;

import example.reception.Intake;

public class Service {
    // Intentional architectural violation: reverse dependency.
    public Intake reception() {
        return new Intake();
    }
    public String accept(String vin) {
        return vin;
    }
}
